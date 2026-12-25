"""Offline checks for the answer pipeline, the API guards and the answer scoring (no Qdrant, no LLM)."""
import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("qdrant_client")
pytest.importorskip("sentence_transformers")

from src.core import qa, retrieval  # noqa: E402
from src.core.citations import build_sources, context_hits  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evaluation"))


def hit(text, rerank=None, page=1):
    return qa.Hit(text=text, score=0.03, payload={"page_start": page, "page_end": page}, page=page,
                  source=f"x/doc{page}.pdf", rerank_score=rerank)


def test_context_takes_whole_chunks_best_first():
    hits = [hit("a" * 1000, page=1), hit("b" * 1000, page=2), hit("c" * 1000, page=3)]
    kept = context_hits(hits, max_chars=2100)
    assert [h.page for h in kept] == [1, 2]          # the third chunk does not fit and is not cut in half


def test_answer_refuses_on_weak_evidence_without_calling_the_llm(monkeypatch):
    monkeypatch.setattr(qa, "retrieve_candidates", lambda *a, **k: [hit("irrelevant", rerank=0.01)])
    monkeypatch.setattr(qa, "ask_model", lambda *a, **k: pytest.fail("the LLM must not be called"))
    res = qa.answer("Bis wann gilt die Bindefrist?")
    assert res.refused and res.reason == "low_rerank_score" and res.text == qa.REFUSAL["de"]


def test_answer_passes_strong_evidence_to_the_llm(monkeypatch):
    monkeypatch.setattr(qa, "retrieve_candidates", lambda *a, **k: [hit("Bindefrist endet am 03.06.2023", rerank=0.9)])
    monkeypatch.setattr(qa, "ask_model", lambda *a, **k: "Am 03.06.2023 [doc1.pdf:p1]")
    res = qa.answer("Bis wann gilt die Bindefrist?")
    assert not res.refused and "03.06.2023" in res.text


def test_refusal_phrases_are_recognised():
    assert qa.is_refusal("Not found in the documents.")
    assert qa.is_refusal("Nicht in den Unterlagen gefunden.")
    assert not qa.is_refusal("Die Bindefrist endet am 03.06.2023.")


def test_answer_scoring():
    from run_answers import answer_matches, citation_correct
    assert answer_matches("Die Bindefrist endet am 03.06.2023.", "Bindefrist: 03.06.2023 [a.pdf:p1]")
    assert not answer_matches("Die Bindefrist endet am 03.06.2023.", "Die Bindefrist endet am 04.06.2023.")
    assert citation_correct("siehe [211_1.pdf:p1-2]", ["211_1.pdf"], [2])
    assert not citation_correct("siehe [211_1.pdf:p3]", ["211_1.pdf"], [2])
    assert citation_correct("[A.pdf:p130-131; p79-80; p29-30]", ["A.pdf"], [79])   # several pages in one bracket
    assert citation_correct("[A.pdf:p19, p20]", ["A.pdf"], [20])


def test_answer_scoring_accepts_right_answers_and_rejects_wrong_ones():
    from run_answers import answer_matches
    date = "The binding period (Bindefrist) ends on 03.06.2023."
    assert answer_matches(date, "03.06.2023 [a.pdf:p1]")                      # a bare date answers a date question
    assert answer_matches(date, "Until June 3, 2023.") and answer_matches(date, "Until 3 June 2023.")
    assert not answer_matches(date, "04.06.2023") and not answer_matches(date, "03.06.2023 or 15.11.2023")
    assert not answer_matches("40 mm", "4 mm [a.pdf:p40]")                    # a page number is not the answer
    assert not answer_matches("65 / 10 DN/PN", "165 / 10 DN/PN")              # nor is a part of a bigger number
    assert answer_matches("14.46 cm² per metre of wall", "14,46 cm² per metre of wall")
    assert not answer_matches("42 m²", "7,000 m2, 10,000 m2")
    pair = ["3.000.000,00 € für Personenschäden", "3.000.000,00 € for personal injury"]
    assert answer_matches(pair, "€3,000,000 for personal injury") and answer_matches(pair, "3.000.000,00 € für Personenschäden")
    assert not answer_matches(pair, "300.000,00 € für Personenschäden")


def test_other_wordings_count_only_when_every_part_is_there():
    from run_answers import is_right
    q = {"question": "Which region and procedure?", "required_tender_ids": ["1"], "expected_answer": "", "also_accept": ["Leipzig, public"]}
    expected = ["04277 Leipzig (Connewitz); Öffentliche Ausschreibung"]
    assert is_right(q, expected, "It is in Leipzig and uses a public procedure.")
    assert not is_right(q, expected, "It is in Leipzig.") and not is_right(q, expected, "It is in Dresden, a public procedure.")


def test_a_comparison_must_name_the_later_tender():
    from run_answers import is_right
    q = {"question": "Which binding period ends later?", "required_tender_ids": ["20040001", "20040002"],
         "expected_answer": "20040002 (binding period until 15.06.2023); the other ends on 24.05.2023."}
    assert not is_right(q, [], "20040001 ends on 24.05.2023 and 20040002 ends on 15.06.2023.")
    assert is_right(q, [], "20040002 ends later, on 15.06.2023 [a.pdf:p1].") and is_right(q, [], "20040002 (15.06.2023)")
    assert is_right(q, [], "20040001 ends on 24.05.2023, while 20040002 ends later on 15.06.2023.")
    assert not is_right(q, [], "20040001 ends later than 20040002, which ends on 15.06.2023.")


def test_a_citation_of_an_unknown_file_is_noticed_and_the_prompt_suggests_none():
    from run_answers import invented_citation
    hits = [hit("Text", page=1)]
    assert invented_citation("siehe [datei.pdf:p3]", hits) and not invented_citation("siehe [doc1.pdf:p1]", hits)
    assert "datei.pdf" not in qa.build_prompt("Bis wann gilt die Frist?", build_sources(hits, 6000))


def test_an_english_question_with_a_german_title_is_english():
    question = "Which contracting authority issued the tender “Zimmer- und Holzbauarbeiten für eine Denkmalpflege” (20047432)?"
    assert {qa.language_of(question) for _ in range(5)} == {"en"}
    assert qa.language_of("Welche Vergabestelle schreibt „Tree Works“ aus?") == "de"
    assert qa.language_of("Wie tief ist die Fuge?") == "de" and qa.language_of("How deep is it?") == "en"
    assert "in English" in qa.build_prompt(question, build_sources([hit("Text")], 6000))


def test_api_refuses_when_no_key_is_configured(monkeypatch):
    from fastapi import HTTPException

    from src.api import security
    monkeypatch.delenv("RAGBOT_API_KEY", raising=False)
    with pytest.raises(HTTPException) as e:
        asyncio.run(security.verify_api_key("dev-key-12345"))
    assert e.value.status_code == 503


def test_rate_limit_is_per_client_and_window():
    from src.api.security import RateLimiter
    rl = RateLimiter(per_minute=2)
    assert rl.allow("a", 0) and rl.allow("a", 1) and not rl.allow("a", 2)
    assert rl.allow("b", 2)            # another client is not affected
    assert rl.allow("a", 61)           # the window moved on


def test_rerank_blend_is_not_swamped_by_a_keyword_score(monkeypatch):
    """A keyword-only hit carries a BM25 score above 10; the reranker's pick must still win."""
    from src.core import qa

    class Fake:
        def compute_score(self, pairs, **kw):
            return [0.05, 0.95]

    monkeypatch.setattr(retrieval, "_reranker", lambda: Fake())
    keyword_hit = qa.Hit(text="a", score=13.2, payload={}, page=1, source="x.pdf")
    vector_hit = qa.Hit(text="b", score=0.68, payload={}, page=1, source="y.pdf")
    out = retrieval._rerank("q", [keyword_hit, vector_hit], qa.CFG)
    assert out[0] is vector_hit


def test_cite_shows_only_the_file_name_even_for_a_windows_path():
    from src.core.citations import cite
    from src.core.retrieval import Hit
    hit = Hit(text="x", score=1.0, source="D:\\data\\extract\\20047433\\211.pdf", payload={"page_start": 1, "page_end": 1})
    assert cite(hit) == "[211.pdf:p1]"


def test_a_database_outage_is_an_error_not_a_refusal(monkeypatch):
    from src.core import search

    class Down:
        def collection_exists(self, name):
            raise ConnectionError("Qdrant is down")
        get_collection = collection_exists
    monkeypatch.setattr(search, "_client", lambda: Down())
    with pytest.raises(ConnectionError):
        qa.answer("Bis wann gilt die Bindefrist?")


def test_a_pure_deadline_question_is_answered_from_the_stored_facts():
    from src.core.facts import direct_answer
    ids = ["20040001", "20040002"]
    facts = [{"tender_id": i, "field": "binding", "value": v} for i, v in zip(ids, ["30.05.2023", "02.06.2023"])]
    later = direct_answer("Which binding period ends later: 20040001 or 20040002?", ids, facts, "en")
    assert later.startswith("20040002") and "02.06.2023 [2] (later date)" in later and "30.05.2023 [1] (earlier date)" in later
    assert direct_answer("Which binding period ends earlier: 20040001 or 20040002?", ids, facts, "en").startswith("20040001")
    assert direct_answer("Welche Bindefrist endet später: 20040001 oder 20040002?", ids, facts[:1], "de") == ""       # one date missing
    # a title may hold any word; the question itself may not ask for anything but the date
    assert direct_answer("Bis wann ist der Bieter bei „Dach- und Fachwerk“ (20040001) gebunden?", ids[:1], facts, "de") == "Die Bindefrist endet am 30.05.2023 [1]."
    for more in ("Which documents are needed by the submission deadline of 20040001?", "Wann ist die Besichtigung vor Ablauf der Bindefrist von 20040001?"):
        assert direct_answer(more, ids[:1], facts, "de") == ""
    two = [facts[0], {**facts[0], "value": "31.05.2023"}]
    assert "different dates" in direct_answer("When does the binding period of 20040001 end?", ids[:1], two, "en")


def test_an_english_question_is_reranked_in_german(monkeypatch):
    from src.core import retrieval
    from src.core.config import CFG
    asked = []
    monkeypatch.setattr(retrieval, "_translate_to_de", lambda q: "Wie tief ist die Fuge im Asphalt?")
    monkeypatch.setattr(retrieval, "_resolve_collections", lambda c, cfg: ["c"])
    monkeypatch.setattr(retrieval, "_search_all", lambda *a: [retrieval.Hit("Fugentiefe 40 mm", 1.0, {})])
    monkeypatch.setattr(retrieval, "_rerank", lambda q, hits, cfg: asked.append(q) or hits)
    retrieval.retrieve_candidates("How deep is the joint in the asphalt layer?", CFG)
    retrieval.retrieve_candidates("Wie tief ist die Fuge in der Schicht?", CFG)
    assert asked == ["Wie tief ist die Fuge im Asphalt?", "Wie tief ist die Fuge in der Schicht?"]


def test_an_outcome_question_is_refused_for_the_library_but_not_for_uploads():
    from src.core import retrieval
    from src.core.config import CFG
    q = "Which company was awarded the contract?"
    library = retrieval.Hit("Seite", 1.0, {"collection": CFG.qdrant_collection}, rerank_score=0.9)
    upload = retrieval.Hit("Zuschlag: Bau GmbH", 1.0, {"collection": CFG.uploads_collection}, rerank_score=0.9)
    assert qa._refusal_reason(q, [library], CFG) == "outcome"
    assert qa._refusal_reason(q, [library, upload], CFG) == ""


def test_without_the_model_the_best_page_is_shown_and_ollama_is_never_called(monkeypatch):
    from src.core import llm, retrieval
    cfg = qa.CFG.model_copy(update={"use_llm": False})
    for module in (qa, llm, retrieval):
        monkeypatch.setattr(module, "client", lambda: pytest.fail("Ollama must not be called"))
    monkeypatch.setattr(retrieval, "_resolve_collections", lambda c, cfg: ["c"])
    monkeypatch.setattr(retrieval, "_search_all", lambda *a: [hit("Einleitung\nDie Fugentiefe beträgt 40 mm")])
    monkeypatch.setattr(retrieval, "_rerank", lambda q, hits, cfg: hits)
    monkeypatch.setattr(qa, "_resolve_collections", lambda c, cfg: ["c"])
    monkeypatch.setattr(retrieval, "_small_translation", lambda q: "Wie tief ist die Fuge?")
    monkeypatch.setattr(qa, "closest_lines", lambda q, texts: (0, "Die Fugentiefe beträgt 40 mm"))
    for question in ("How deep is the joint?", "Wie groß ist die Fugentiefe?"):
        a = qa.answer(question, cfg)
        assert a.reason == "no_model" and "[doc1.pdf:p1]" in a.text and not a.verified and not a.refused
        assert [e["type"] for e in qa.answer_stream(question, cfg, use_cache=False)] == ["sources", "token", "done"]
    assert "Fugentiefe" in a.citations[0]["quote"]


def test_closest_lines_picks_the_passage_and_the_neighbouring_lines(monkeypatch):
    from src.core import retrieval

    class Judge:
        def compute_score(self, pairs, **_):
            assert all(q == "Fugentiefe?" for q, _ in pairs)
            return [float("40 mm" in w and "Tiefe" in w) for _, w in pairs]
    monkeypatch.setattr(retrieval, "_reranker", lambda: Judge())
    n, lines = retrieval.closest_lines("Fugentiefe?", ["Einleitung", "a\nb\nc\nTiefe\n40 mm\nd"], size=2)
    assert (n, lines) == (1, "Tiefe 40 mm")


def test_the_small_translation_keeps_titles_as_asked(monkeypatch):
    from src.core import retrieval
    seen = []

    class Batch(dict):
        def to(self, _):
            return self

    class Tokens:
        shape = (1, 9)

    class Tokenizer:
        reply = ""

        def __call__(self, texts, **_):
            seen.extend(texts)
            return Batch(input_ids=Tokens())

        def decode(self, *_, **__):
            return self.reply

    class Model:
        device = "cpu"

        def generate(self, **_):
            return ["ids"]
    tokenizer = Tokenizer()
    monkeypatch.setattr(retrieval, "_translator", lambda: (tokenizer, Model()))
    for reply, wanted in (('Wer baut "Lager Klär"?', "Wer baut “Lager Klärschlamm”?"), ("Wer baut Lager?", "Wer baut Lager? “Lager Klärschlamm”")):
        retrieval._small_translation.cache_clear()
        tokenizer.reply = reply
        assert retrieval._small_translation("Who builds “Lager Klärschlamm”?") == wanted
    assert seen[0] == 'Who builds "Lager Klärschlamm"?'     # curly quotes make the model write dots without end
    retrieval._small_translation.cache_clear()
