"""Filters and counts over all tenders: right lists, and no list at all when a condition is not understood."""
from datetime import date

import pytest

from src.core.across import across


def tender(tid, title, place, kind="construction", trades="", due=None, bound=None, issuer="Stadt Musterstadt"):
    dates = {f: {"value": v, "quote": f"Frist {v}", "rel_path": f"{tid}/a/form.pdf", "page_start": 1, "page_end": 1, "others": []}
             for f, v in (("submission", due), ("binding", bound)) if v}
    return tid, {"id": tid, "title": title, "place": place, "kind": kind, "trades": trades, "issuer": issuer, "published": "06.04.2023", "dates": dates}


LIBRARY = dict([
    tender("20040001", "Dachdeckerarbeiten", "04109 Leipzig (Zentrum)", due="19.04.2023", bound="24.05.2023"),
    tender("20040002", "Ausbau des Dachbodens", "12347 Berlin (Britz)", trades="Maurerarbeiten", due="03.05.2023"),
    tender("20040003", "Malerarbeiten an einer Schule", "04277 Leipzig (Connewitz)"),
    tender("20040004", "Lieferung von Möbeln", "50931 Köln (Lindenthal)", kind="supplies", due="02.06.2023", issuer="Bundesvereinigung"),
    tender("20040005", "Sanierung", "50931 Köln (Lindenthal)", trades="Dachdeckarbeiten", due="19.04.2023"),
])


@pytest.mark.parametrize("question, lang, ids", [
    ("How many tenders are there for roofing work?", "en", ["20040001", "20040005"]),              # not the attic conversion
    ("Wie viele Ausschreibungen gibt es für Dacharbeiten?", "de", ["20040001", "20040005"]),
    ("Which tenders in Leipzig have a submission deadline in May 2023?", "en", []),                # its binding period ends in May
    ("Which tenders in Leipzig have a binding period ending in May 2023?", "en", ["20040001"]),
    ("Which tenders are due before 3 May 2023?", "en", ["20040001", "20040005"]),
    ("Which tenders in Leipzig close in April?", "en", ["20040001"]),
    ("Which tenders are due by 03.05.2023?", "en", ["20040001", "20040005", "20040002"]),
    ("Welche Ausschreibungen enden nach dem 03.05.2023?", "de", ["20040004"]),
    ("Which tenders are due between 1 May 2023 and 2 June 2023?", "en", ["20040002", "20040004"]),
    ("Which tender has the latest deadline?", "en", ["20040004"]),
    ("Which tenders are due in June?", "en", ["20040004"]),                                        # the year of the stored dates
    ("Which supply tenders are in Cologne?", "en", ["20040004"]),
    ("Which tenders are for schools?", "en", ["20040003"]),
    ("List all tenders for cleaning", "en", []),                                                   # the issuer "Bundesvereinigung" is no "reinigung"
    ("Welche Ausschreibungen der Bundesvereinigung gibt es?", "de", ["20040004"]),
    ("Which tenders are still open?", "en", ["20040004"]),
    ("Which tenders are in Bavaria?", "en", []),
    ("How many tenders require a site visit?", "en", []),
])
def test_filters(question, lang, ids):
    assert across(question, LIBRARY, lang, today=date(2023, 5, 10))["ids"] == ids


@pytest.mark.parametrize("question", [
    "Which tenders are not in Leipzig?", "Which tenders require a site visit?", "Which tenders may be extended?", "Which tenders are for roofing or painting?",
    "Which tenders are due next week?", "Which tenders are due on 31.02.2023?", "What is the submission deadline of tender 20040001?",
    "What must a bidder submit?", "Welche Ausschreibungen verlangen Referenzen?", 'What is the tender “Dachdeckerarbeiten” about?',
])
def test_other_questions_are_left_alone(question):
    assert across(question, LIBRARY) is None


def test_the_answer_says_what_is_missing_and_where_a_date_stands():
    found = across("Which tenders in Leipzig have a submission deadline in April 2023?", LIBRARY)
    assert "[form.pdf:p1]" in found["text"] and "Note: 1 more matching tender has no stored date" in found["text"]
    assert [(c["tender_id"], c["rel_path"], c["quote"]) for c in found["citations"]] == [("20040001", "20040001/a/form.pdf", "Frist 19.04.2023")]
    assert "federal state" in across("Which tenders are in Bavaria?", LIBRARY)["text"]
    assert across("How many tenders require a site visit?", LIBRARY)["text"].startswith("I cannot count this")


def test_the_pipeline_answers_a_filter_without_search_or_model(monkeypatch):
    pytest.importorskip("qdrant_client")
    pytest.importorskip("sentence_transformers")
    from src.core import qa
    monkeypatch.setattr(qa, "tenders", lambda: LIBRARY)
    monkeypatch.setattr(qa, "_resolve_collections", lambda c, cfg: list(c or [cfg.qdrant_collection]))
    monkeypatch.setattr(qa, "retrieve_candidates", lambda *a, **k: pytest.fail("no search needed"))
    question = "Which tenders in Leipzig have a submission deadline in April 2023?"
    assert qa.answer(question).reason == "table" and qa.answer(question).verified
    assert [e["type"] for e in qa.answer_stream(question)] == ["sources", "token", "done"]
    assert qa._across_tenders(question, [qa.CFG.uploads_collection], qa.CFG, 0.0) is None      # the list knows nothing about uploads
