"""Offline checks for the answer pipeline, the API guards and the answer scoring (no Qdrant, no LLM)."""
import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("qdrant_client")
pytest.importorskip("sentence_transformers")

from src.core import qa  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "evaluation"))


def hit(text, rerank=None, page=1):
    return qa.Hit(text=text, score=0.03, payload={"page_start": page, "page_end": page}, page=page,
                  source=f"x/doc{page}.pdf", rerank_score=rerank)


def test_context_takes_whole_chunks_best_first():
    hits = [hit("a" * 1000, page=1), hit("b" * 1000, page=2), hit("c" * 1000, page=3)]
    kept = qa.context_hits(hits, max_chars=2100)
    assert [h.page for h in kept] == [1, 2]          # the third chunk does not fit and is not cut in half


def test_answer_refuses_on_weak_evidence_without_calling_the_llm(monkeypatch):
    monkeypatch.setattr(qa, "retrieve_candidates", lambda *a, **k: [hit("irrelevant", rerank=0.01)])
    monkeypatch.setattr(qa, "_ask_llm", lambda *a, **k: pytest.fail("the LLM must not be called"))
    res = qa.answer("Bis wann gilt die Bindefrist?")
    assert res.refused and res.reason == "low_rerank_score" and res.text == qa.REFUSAL["de"]


def test_answer_passes_strong_evidence_to_the_llm(monkeypatch):
    monkeypatch.setattr(qa, "retrieve_candidates", lambda *a, **k: [hit("Bindefrist endet am 03.06.2023", rerank=0.9)])
    monkeypatch.setattr(qa, "_ask_llm", lambda *a, **k: "Am 03.06.2023 [doc1.pdf:p1]")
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

    monkeypatch.setattr(qa, "_reranker", lambda: Fake())
    keyword_hit = qa.Hit(text="a", score=13.2, payload={}, page=1, source="x.pdf")
    vector_hit = qa.Hit(text="b", score=0.68, payload={}, page=1, source="y.pdf")
    out = qa._rerank("q", [keyword_hit, vector_hit], qa.CFG)
    assert out[0] is vector_hit


def test_cite_shows_only_the_file_name_even_for_a_windows_path():
    from src.core.qa import Hit, cite
    hit = Hit(text="x", score=1.0, source="D:\\data\\extract\\20047433\\211.pdf", payload={"page_start": 1, "page_end": 1})
    assert cite(hit) == "[211.pdf:p1]"
