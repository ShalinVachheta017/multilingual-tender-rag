"""What must hold when a model is down, when two questions run at once, and when an upload fails."""
import threading
import time

import pytest

from src.core import facts, qa, retrieval, search
from src.core.chunking import PageAwareChunker
from src.core.domain import DocumentPage


def make_hit(score=None, **payload):
    return qa.Hit(text="Die Fugentiefe beträgt 40 mm", score=1.0, payload={"rel_path": "doc1.pdf", "page_start": 1, "page_end": 1, **payload}, rerank_score=score)


def test_two_questions_never_use_the_reranker_at_the_same_time(monkeypatch):
    inside, most = [], []

    class Fake:
        def compute_score(self, pairs, **_):
            inside.append(1)
            most.append(len(inside))
            time.sleep(0.02)
            inside.pop()
            return [0.5] * len(pairs)
    monkeypatch.setattr(retrieval, "_reranker", lambda: Fake())
    threads = [threading.Thread(target=retrieval._rerank, args=("q", [make_hit()], qa.CFG)) for _ in range(5)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(most) == 5 and max(most) == 1


def test_the_small_model_translates_when_ollama_is_down(monkeypatch):
    def down():
        raise ConnectionError("no Ollama")
    monkeypatch.setattr(retrieval, "client", down)
    monkeypatch.setattr(retrieval, "_small_translation", lambda q: "Wie tief ist die Fuge?")
    assert retrieval.german_question("How deep is the joint in the road?", qa.CFG) == "Wie tief ist die Fuge?"


@pytest.fixture
def pipeline(monkeypatch):
    """The answer pipeline with one passage and no models."""
    hits = [make_hit(0.9, collection=qa.CFG.qdrant_collection)]
    monkeypatch.setattr(qa, "_resolve_collections", lambda c, cfg: ["c"])
    monkeypatch.setattr(qa, "index_version", lambda names: "1")
    monkeypatch.setattr(qa, "retrieve_candidates", lambda *a, **k: hits)
    monkeypatch.setattr(qa, "closest_lines", lambda q, texts: (0, texts[0]))
    monkeypatch.setattr(qa, "german_question", lambda q, cfg: q)
    monkeypatch.setattr(qa, "ask_model", lambda *a: f"{qa.UNAVAILABLE} - Ollama: down]")
    qa.CACHE.clear()
    yield hits
    qa.CACHE.clear()


def test_with_ollama_down_the_closest_lines_are_shown_and_not_kept(pipeline, monkeypatch):
    cfg = qa.CFG.model_copy(update={"use_llm": True, "use_facts": False})
    a = qa.answer("Wie tief ist die Fuge?", cfg, use_cache=True)
    assert a.reason == "model_down" and "nicht erreichbar" in a.text and "40 mm" in a.citations[0]["quote"] and not a.verified
    monkeypatch.setattr(qa, "ask_model", lambda *a: "40 mm [1]\nZITAT: Die Fugentiefe beträgt 40 mm")
    b = qa.answer("Wie tief ist die Fuge?", cfg, use_cache=True)
    assert b.verified and not b.cached
    assert qa.answer("Wie tief ist die Fuge?", cfg, use_cache=True).cached


def test_an_answer_without_the_reranker_is_not_kept(pipeline, monkeypatch):
    cfg = qa.CFG.model_copy(update={"use_llm": True, "use_facts": False, "use_rerank": True})
    pipeline[0].rerank_score = None
    monkeypatch.setattr(qa, "ask_model", lambda *a: "40 mm [1]\nZITAT: Die Fugentiefe beträgt 40 mm")
    qa.answer("Wie tief ist die Fuge?", cfg, use_cache=True)
    assert not qa.answer("Wie tief ist die Fuge?", cfg, use_cache=True).cached


def test_the_refusal_looks_at_the_best_reranker_score():
    cfg = qa.CFG.model_copy(update={"min_rerank_score": 0.05})
    assert qa._refusal_reason("Wie tief ist die Fuge?", [make_hit(0.04), make_hit(0.25)], cfg) == ""
    assert qa._refusal_reason("Wie tief ist die Fuge?", [make_hit(0.04), make_hit(0.01)], cfg) == "low_rerank_score"


def test_an_unknown_tender_is_not_answered_from_another_one(monkeypatch):
    calls = []

    class Client:
        def query_points(self, query_filter=None, **_):
            calls.append(query_filter)
            return type("R", (), {"points": [] if query_filter else [type("P", (), {"score": 0.9, "id": 1, "payload": {}})()]})()
    monkeypatch.setattr(search, "_client", lambda: Client())
    monkeypatch.setattr(search, "_check_collection", lambda c: None)
    monkeypatch.setattr(search, "embed_query", lambda q: [0.0])
    question = "Who is the contact for tender 99999999?"
    assert search.search_dense(question) == [] and len(calls) == 1
    assert search.search_dense(question, collection=search.CFG.uploads_collection)      # uploads carry no tender number


@pytest.mark.parametrize("question", [
    "By when must bidder questions be submitted for tender 20046645?", "Bis wann können Fragen zum Angebot eingereicht werden (Tender 20046645)?",
    "When must the references be submitted for tender 20046645?", "Wann beginnt die Bindefrist der Ausschreibung 20046645?"])
def test_a_question_about_another_date_is_not_answered_with_the_stored_one(question):
    assert not facts.only_about_dates(question)
    assert facts.facts_for(question, ["20046645"], "any") == []
    assert facts.only_about_dates("Wann endet die Angebotsfrist der Ausschreibung 20046645?")


def test_a_wrong_single_digit_with_a_unit_is_not_verified():
    sources = qa.build_sources([qa.Hit(text="Die Gewährleistung beträgt 4 Jahre", score=1.0, payload={"rel_path": "a.pdf", "page_start": 1, "page_end": 1})], 6000)
    reply = "{} Jahre [1]\nZITAT: Die Gewährleistung beträgt 4 Jahre"
    assert not qa.resolve(reply.format(5), "Wie lange?", sources).verified
    assert qa.resolve(reply.format(4), "Wie lange?", sources).verified


def test_the_repeated_end_of_a_chunk_keeps_its_own_page():
    pages = [DocumentPage(page_number=1, text="a" * 900, source_path="x"), DocumentPage(page_number=2, text="b" * 900, source_path="x")]
    chunks = PageAwareChunker(1000, 400).split(pages)
    assert [(c.page_start, c.page_end) for c in chunks][:2] == [(1, 2), (1, 2)]      # the second one starts with 300 letters of page 1
    assert all(("a" in c.text) == (c.page_start == 1) for c in chunks)


def test_new_facts_are_read_without_a_restart(monkeypatch, tmp_path):
    import os
    path = tmp_path / "facts.json"
    monkeypatch.setattr(facts, "facts_path", lambda c: path)
    assert facts.load("c") == {}
    for n, text in enumerate(('{"1": []}', '{"2": []}'), start=1):
        path.write_text(text, encoding="utf-8")
        os.utime(path, (n * 1000, n * 1000))
        assert list(facts.load("c")) == [str(n)]


def test_a_failed_upload_leaves_nothing_behind(monkeypatch, tmp_path):
    from src.core import uploads
    forgotten = []
    monkeypatch.setattr(uploads.CFG, "uploads_dir", tmp_path)
    manager = uploads.UploadManager()
    monkeypatch.setattr(manager, "_forget", forgotten.append)

    def broken(job, data):
        (tmp_path / "abc").mkdir()
        job.update(doc_id="abc", chunks=3)
        raise RuntimeError("out of memory")
    monkeypatch.setattr(manager, "_index", broken)
    job = {"id": "1", "doc_id": None, "chunks": 0, "status": "running"}
    manager._process(job, b"")
    assert job["status"] == "failed" and forgotten == ["abc"] and not (tmp_path / "abc").exists()


def test_a_long_file_name_keeps_its_ending():
    from src.core.uploads import safe_name
    assert safe_name("a" * 200 + ".pdf") == "a" * 110 + ".pdf"
    assert safe_name("") == "document"


def test_health_tells_an_empty_library_from_a_dead_database(monkeypatch):
    from fastapi.testclient import TestClient

    from src.api.main import app

    class Empty:
        def collection_exists(self, _):
            return False

    def dead():
        raise ConnectionError(r"D:\secret\path")
    client = TestClient(app)         # without "with": the models are not loaded
    monkeypatch.setattr(search, "_client", lambda: Empty())
    r = client.get("/health")
    assert r.status_code == 200 and r.json()["points"] == 0
    monkeypatch.setattr(search, "_client", dead)
    r = client.get("/health")
    assert r.status_code == 503 and "secret" not in r.text


def test_contact_data_and_local_paths_stay_on_the_server():
    from src.api.common import public_metadata
    assert public_metadata({"titel": "Neubau", "e_mail": "a@example.org", "source_path": r"D:\x.pdf", "text": "t"}) == {"titel": "Neubau"}


def test_the_text_only_model_keeps_the_language_model_and_drops_the_pictures():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).parents[2] / "scripts" / "deployment" / "text_only_model.py"
    spec = importlib.util.spec_from_file_location("text_only_model", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    shown = "# made by ollama\nFROM language.gguf\nFROM pictures.gguf\nTEMPLATE x\nPARAMETER stop y\n"
    assert module.text_only(shown) == "FROM language.gguf\nTEMPLATE x\nPARAMETER stop y\n"


def test_the_build_script_fills_the_collection_the_app_reads():
    from src.core.config import AppConfig
    from src.core.embedder_presets import env_for
    fields, env = AppConfig.model_fields, env_for("bge-m3")
    assert fields["qdrant_collection"].default == env["RAGBOT_QDRANT_COLLECTION"]
    assert fields["uploads_collection"].default == env["RAGBOT_UPLOADS_COLLECTION"]


def test_the_models_are_unloaded_when_nobody_asks(monkeypatch):
    unloaded = []

    class Model:
        def __init__(self, name):
            self.cache_clear = lambda: unloaded.append(name)

        def __call__(self):
            return self

        def compute_score(self, pairs, **_):
            return [0.5] * len(pairs)
    for name in ("_reranker", "_embedder", "_translator"):
        monkeypatch.setattr(retrieval, name, Model(name))
    assert retrieval.rerank_scores([("a", "b")]) == [0.5]
    first = retrieval._idle
    retrieval.rerank_scores([("a", "b")])
    assert first.finished.is_set() and retrieval._idle is not first       # a new question starts the wait again
    retrieval._unload()                                                   # called by anything but the waiting timer: nothing happens
    assert unloaded == []
    retrieval._idle.cancel()
    monkeypatch.setattr(retrieval, "_idle", threading.Timer(0, retrieval._unload))
    retrieval._idle.start()
    retrieval._idle.join(20)
    assert unloaded == ["_reranker", "_embedder", "_translator"]
