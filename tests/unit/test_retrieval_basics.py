"""Offline checks for the pure retrieval helpers (no Qdrant, no models needed)."""
from types import SimpleNamespace

import pytest

pytest.importorskip("qdrant_client")
pytest.importorskip("sentence_transformers")

from src.core.search import detect_tender_id, rrf  # noqa: E402


def test_detect_tender_id():
    assert detect_tender_id("DTAD-ID 20046891") == "20046891"
    assert detect_tender_id("tender 20047108 Fristen?") == "20047108"
    assert detect_tender_id("Vergabe20046893") == "20046893"
    assert detect_tender_id(" 20046891 ") == "20046891"
    assert detect_tender_id("Frist 2024 Angebot") is None


def test_tender_id_in_brackets_only_if_it_is_a_known_tender(monkeypatch):
    from src.core import search
    monkeypatch.setattr(search, "known_tender_ids", lambda: frozenset({"20047432"}))
    assert search.detect_tender_id("Who issues the tender “Zimmerarbeiten” (20047432)?") == "20047432"
    assert search.detect_tender_id("Unterlagen vom 20230406 (Datum)") is None   # a date, not a tender


def test_rrf_prefers_items_found_by_both_lists():
    a, b, c = (SimpleNamespace(id=i) for i in "abc")
    fused = rrf([[a, b], [c, b]])
    assert [x.id for x in fused][0] == "b"      # b is in both lists
    assert {x.id for x in fused} == {"a", "b", "c"}  # nothing lost, no duplicates
    assert len(fused) == 3


def test_retrieve_candidates_searches_deep_then_cuts(monkeypatch):
    from src.core import retrieval as qa
    seen = {}

    def fake_search(query, limit, collection=None):
        seen["limit"] = limit
        return [SimpleNamespace(id=i, score=1 / (i + 1), payload={"text": f"t{i}"}) for i in range(limit)]

    monkeypatch.setattr(qa, "search_hybrid", fake_search)
    cfg = qa.CFG.model_copy(update={"use_rerank": False, "dual_query": False, "force_german_retrieval": False, "topk_candidate": 50})
    hits = qa.retrieve_candidates("Frist", cfg, limit=5)
    assert seen["limit"] == 50      # the pool is searched in full ...
    assert len(hits) == 5           # ... and only then cut to what the caller asked for


def test_bm25_file_is_per_collection():
    from src.core.config import AppConfig
    a = AppConfig(qdrant_collection="mini_a").bm25_path
    b = AppConfig(qdrant_collection="mini_b").bm25_path
    assert a != b and a.name == "bm25_mini_a.pkl"


def test_same_file_in_two_tenders_gets_different_point_ids():
    from src.core.index import Indexer
    point_id = Indexer._point_id        # uses no instance data, so it can be called without loading a model
    a = point_id(None, "20046980/x/form.pdf", "samehash", 0)
    b = point_id(None, "20046981/x/form.pdf", "samehash", 0)
    assert a != b                                              # one point per tender, not one per content hash
    assert a == point_id(None, "20046980/x/form.pdf", "samehash", 0)   # still stable, so re-running adds nothing


def test_keyword_search_stays_inside_the_named_tender():
    from src.core.hybrid_search import BM25Index
    index = BM25Index()
    index.build_index([{"id": f"other{i}", "text": "Bindefrist Bindefrist Angebot", "metadata": {"dtad_id": "1"}} for i in range(5)]
                      + [{"id": "mine", "text": "Die Bindefrist endet im Mai, weitere Angaben folgen", "metadata": {"dtad_id": "2"}},
                         {"id": "unrelated", "text": "Geländer aus Stahl", "metadata": {"dtad_id": "2"}}]
                      + [{"id": f"filler{i}", "text": "Mauerwerk Ziegel", "metadata": {"dtad_id": "3"}} for i in range(20)])
    assert "mine" not in [d for d, _ in index.search("Bindefrist", top_k=3)]                     # other tenders take the places
    assert [d for d, _ in index.search("Bindefrist", top_k=3, tender_id="2")] == ["mine"]         # and a passage without the word is no hit


def test_the_model_call_has_a_time_limit():
    from src.core.config import CFG
    from src.core.llm import client
    assert client()._client.timeout.read == CFG.llm_timeout_s


def test_the_api_offers_the_model_as_many_passages_as_the_evaluation():
    from src.api.models.requests import ChatRequest
    from src.core.config import CFG
    assert ChatRequest(query="Frist?").top_k == CFG.final_k


def test_the_word_table_gives_the_scores_of_the_library():
    from src.core.hybrid_search import BM25Index, tokenize_german
    index = BM25Index()
    index.build_index([{"id": str(n), "text": t} for n, t in enumerate(["Asphalt und Fugen im Asphalt", "Dach decken", "Fugen am Dach, Fugen im Bad", "Maler"])])
    words = tokenize_german("Fugen Fugen Dach unbekannt")
    assert index._scores(words) == pytest.approx(index.bm25.get_scores(words))
