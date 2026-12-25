"""Citations are checked by code; key dates are read by rule; the quote is marked in the PDF (no Qdrant, no LLM)."""
import pytest

pytest.importorskip("qdrant_client")
pytest.importorskip("sentence_transformers")
pymupdf = pytest.importorskip("pymupdf")

from src.core import facts, qa, retrieval  # noqa: E402
from src.core.citations import build_sources, resolve  # noqa: E402
from src.core.textmatch import contains, highlight_pdf  # noqa: E402


def hit(text, name="a.pdf", page=1, **payload):
    return retrieval.Hit(text=text, score=1.0, page=page, source=name,
                         payload={"rel_path": f"1/{name}", "page_start": page, "page_end": page, "collection": "c", **payload})


SOURCES = build_sources([hit("Ablauf der Angebotsfrist 25.04.2023, 10:00 Uhr", "a.pdf", 3), hit("Die Binde-\nfrist endet am 26.05.2023.", "b.pdf", 7)], 6000)
QUESTION = "Bis wann ist der Bieter gebunden?"


def test_quote_matching_ignores_layout_but_not_content():
    assert contains("Die Binde-\nfrist  endet am: 26.05.2023", "Bindefrist endet am 26.05.2023")
    assert contains("Die Frist beginnt heute und endet am 26.05.2023", "Die Frist ... endet am 26.05.2023")
    assert not contains("Bindefrist endet am 26.05.2023", "Bindefrist endet am 27.05.2023")
    assert not contains("Tiefe 140 mm", "40 mm") and not contains("anything", "")


def test_the_number_becomes_the_real_file_and_page():
    r = resolve("Bis zum 26.05.2023 [2].\nZITAT: „Bindefrist endet am 26.05.2023“", QUESTION, SOURCES)
    assert r.text == "Bis zum 26.05.2023 [b.pdf:p7]." and r.verified
    assert r.citations[0]["quoted_by_model"] and r.citations[0]["rel_path"] == "1/b.pdf"


def test_a_wrong_source_number_is_corrected_by_the_quote():
    r = resolve("26.05.2023 [1]\nZITAT: Bindefrist endet am 26.05.2023", QUESTION, SOURCES)
    assert "[b.pdf:p7]" in r.text and "a.pdf" not in r.text and r.verified


def test_invented_sources_and_numbers_are_never_confirmed():
    r = resolve("26.05.2023 [datei.pdf:p3] [9]", QUESTION, SOURCES)
    assert "datei.pdf" not in r.text and "[9]" not in r.text and "[b.pdf:p7]" in r.text      # the source that holds the date
    wrong = resolve("Bis zum 31.12.2023 [2]\nZITAT: Bindefrist endet am 31.12.2023", QUESTION, SOURCES)
    assert not wrong.verified                                                                # neither quote nor date is in the source
    half = resolve("Bis zum 31.12.2023 [2]\nZITAT: Bindefrist endet am 26.05.2023", QUESTION, SOURCES)
    assert not half.verified                                                                 # a true quote does not cover a wrong date


def test_a_number_alone_does_not_verify_an_answer_unless_it_is_a_stored_fact():
    assert not resolve("Der Preis beträgt 26.05.2023 [2]", QUESTION, SOURCES).verified       # the date is on the page, but nothing was quoted
    stored = build_sources([hit("Bindefrist endet am 26.05.2023", fact="binding")], 6000)
    assert resolve("Die Bindefrist endet am 26.05.2023 [1].", QUESTION, stored).verified


def test_the_table_row_has_its_own_label():
    sources = build_sources([hit("Seite", dtad_id="20040001", titel="Neubau Salzlager")], 6000)
    r = resolve("Neubau Salzlager [1]\nZITAT: Neubau Salzlager", "Worum geht es?", sources)
    assert r.text == "Neubau Salzlager [Ausschreibungsdaten 20040001]" and r.verified


def test_an_answer_is_shown_only_when_its_quote_answers_the_question(monkeypatch):
    monkeypatch.setattr(qa, "retrieve_candidates", lambda *a, **k: [hit("Bindefrist endet am 26.05.2023")])
    good = {"answer_is_in_sources": True, "quote": "Bindefrist endet am 26.05.2023", "source": 1, "answer": "26.05.2023"}

    def model(reply, passes):
        monkeypatch.setattr(qa, "ask_json", lambda prompt, schema, *a, **k: reply if schema is qa.REPLY else {"answers_the_question": passes})
    model(good, True)
    events = list(qa.answer_stream(QUESTION, use_cache=False))
    shown = "".join(e["text"] for e in events if e["type"] == "token")
    assert shown == "26.05.2023 [a.pdf:p1]" == events[-1]["answer"].text and events[-1]["answer"].verified
    for reply, passes in ((good, False), ({**good, "answer_is_in_sources": False}, True), ({**good, "answer": ""}, True), ({}, True)):
        model(reply, passes)
        assert qa.answer(QUESTION).refused


def test_a_prompt_that_is_too_long_drops_the_weakest_passage(monkeypatch):
    seen = []

    def ask_json(prompt, schema, *a, **k):
        if schema is qa.CHECK:
            return {"answers_the_question": True}
        seen.append(prompt.count("Seite"))
        if len(seen) < 3:
            raise RuntimeError("the prompt is longer than the context length currently available to the model")
        return {"answer_is_in_sources": True, "quote": "Seite A", "source": 1, "answer": "A"}
    monkeypatch.setattr(qa, "ask_json", ask_json)
    sources = build_sources([hit("Seite A", page=1), hit("Seite B", page=2), hit("Seite C", page=3)], 6000)
    assert qa.ask_model(QUESTION, sources, "m") == "A [1]\nZITAT: Seite A" and seen == [3, 2, 1]


def test_key_dates_are_read_from_the_usual_wordings():
    text = ("Ablauf der Angebotsfrist\nDatum 25.04.2023 Uhrzeit 10:00\nBindefrist endet am: *)\n9.6.23\n"
            "Zuschlagsfrist\n01.07.2023\nBindefrist:\nBauzeit:20.03.2023")
    got = {(f["field"], f["value"]) for f in facts.extract({"rel_path": "1/a.pdf", "chunks": [{"text": text, "page_start": 2, "page_end": 2}]})}
    assert got == {("submission", "25.04.2023"), ("binding", "09.06.2023"), ("binding", "01.07.2023")}   # not the building period


def test_only_deadline_questions_use_the_stored_dates():
    assert facts.asked_fields("Until which date is a bidder bound to their offer?") == ["binding"]
    assert facts.asked_fields("Bis wann muss das Angebot eingereicht werden?") == ["submission"]
    assert facts.asked_fields("Wer hat den Zuschlag erhalten und mit welchem Angebotspreis?") == []


def test_a_comparison_searches_every_tender_and_puts_the_dates_first(monkeypatch):
    from types import SimpleNamespace

    from src.core import search
    monkeypatch.setattr(search, "known_tender_ids", lambda: frozenset({"20040001", "20040002"}))
    asked = []

    def fake_search(query, limit, collection=None, tender_id=None):
        asked.append(tender_id)
        return [SimpleNamespace(id=f"{tender_id}-{i}", score=1.0, payload={"text": "t", "dtad_id": tender_id}) for i in range(5)]
    monkeypatch.setattr(retrieval, "search_hybrid", fake_search)
    monkeypatch.setattr(facts, "load", lambda c: {t: [{"field": "binding", "value": "01.06.2023", "quote": "Bindefrist endet am 01.06.2023",
                                                      "rel_path": f"{t}/a.pdf", "page_start": 1, "page_end": 1}] for t in ("20040001", "20040002")})
    cfg = retrieval.CFG.model_copy(update={"use_rerank": False, "dual_query": False})
    hits = retrieval.retrieve_candidates("Welche Bindefrist endet später: 20040001 oder 20040002?", cfg, limit=5)
    assert asked == ["20040001", "20040002"]
    assert [h.payload["dtad_id"] for h in hits] == ["20040001", "20040002", "20040001", "20040002", "20040001"]
    assert hits[0].payload["fact"] == hits[1].payload["fact"] == "binding" and "fact" not in hits[2].payload


@pytest.mark.parametrize("rotation", [0, 90])
def test_highlight_marks_the_quote_on_the_right_page(tmp_path, rotation):
    path = tmp_path / "a.pdf"
    doc = pymupdf.open()
    for text in ("Diese Seite enthält nur allgemeine Hinweise zum Verfahren und keine Termine.",
                 "Allgemeine Angaben zum Verfahren und zu den Unterlagen.\nDie Binde-\nfrist endet am 26.05.2023 um 24 Uhr.\nWeitere Angaben folgen."):
        doc.new_page().insert_text((72, 100), text)
    doc[1].set_rotation(rotation)
    doc.save(path)
    before = path.read_bytes()
    data, page = highlight_pdf(path, "Bindefrist endet am 26.05.2023", 1, 2)
    assert page == 2 and path.read_bytes() == before                    # found on the second page; the original is untouched
    marked = pymupdf.open(stream=data)
    marks = [a.vertices for a in marked[1].annots()][0]                  # four corners per marked line
    boxes = [pymupdf.Quad(marks[i:i + 4]).rect for i in range(0, len(marks), 4)]
    words = [w[4] for w in marked[1].get_text("words") if any((pymupdf.Rect(w[:4]) & b).get_area() > 0.5 * pymupdf.Rect(w[:4]).get_area() for b in boxes)]
    assert words == ["Binde-", "frist", "endet", "am", "26.05.2023"]
    assert highlight_pdf(path, "Bindefrist endet am 27.12.2025 oder nie", 1, 1)[1] is None


ROW = {"dtad_id": "20040001", "titel": "Neubau Salzlager", "region": "04277 Leipzig (Connewitz)", "verfahrensart": "Öffentliche Ausschreibung",
       "vergabestelle_komplett": "Stadt Musterstadt - Zentrale Vergabestelle Postanschrift Rathausplatz 1 Ort 12345 Musterstadt"}


@pytest.mark.parametrize("question, expected", [
    ("Welche Vergabestelle schreibt die Ausschreibung „Neubau und Abbruch“ (20040001) aus?", "Stadt Musterstadt - Zentrale Vergabestelle"),
    ("Which contracting authority issued the tender “Neubau” (20040001)?", "Stadt Musterstadt - Zentrale Vergabestelle"),
    ("What is the tender with DTAD-ID 20040001 about?", "Neubau Salzlager"),
    ("In welcher Region liegt die Ausschreibung (20040001) und welche Verfahrensart wird verwendet?", "04277 Leipzig (Connewitz); Öffentliche Ausschreibung"),
])
def test_table_questions_are_answered_by_code_with_a_checked_quote(monkeypatch, question, expected):
    monkeypatch.setattr(qa, "detect_tender_ids", lambda q: ["20040001"])
    r = qa._from_facts(question, [hit("Seite", **ROW)], {})
    assert r.text == f"{expected} [Ausschreibungsdaten 20040001]" and r.verified


@pytest.mark.parametrize("question", [
    "Welche E-Mail hat die Vergabestelle der Ausschreibung 20040001?", "Where is the contracting authority of tender 20040001 located?",
    "Worum geht es in Anlage 5 der Ausschreibung 20040001?", "Which contracting authority issued the permit for tender 20040001?",
])
def test_other_questions_about_the_tender_go_to_the_model(monkeypatch, question):
    monkeypatch.setattr(qa, "detect_tender_ids", lambda q: ["20040001"])
    assert qa._from_facts(question, [hit("Seite", **ROW)], {}) is None


def test_an_issuer_is_only_used_when_its_address_can_be_cut_off():
    assert facts.issuer_name("Staatliches Baumanagement Weser-Leine Straße Brückenstraße 8 Plz, Ort 31582") == "Staatliches Baumanagement Weser-Leine"
    assert facts.issuer_name("Stadt Leipzig, Amt für Gebäudemanagement Prager Straße 118 - 136 04092 Leipzig; E-Mail: a@b.de") == "Stadt Leipzig, Amt für Gebäudemanagement"
    assert facts.issuer_name("Stadt Kempen Buttermarkt 1 47906 Kempen Telefon: 1") == "Stadt Kempen"
    assert facts.issuer_name("Stadt Flensburg - Zentrale Vergabestelle Postanschrift Rathausplatz 1 Bezeichnung Schule") == "Stadt Flensburg - Zentrale Vergabestelle"
    assert facts.issuer_name("Zur Angebotsabgabe/ Teilnahme auffordernde Stelle Bezeichnung Stadtverwaltung Lahnstein Postanschrift D 1") == "Stadtverwaltung Lahnstein"
    assert facts.issuer_name("Gemeinde Kalefeld Kleiner Hagen 4, 37589 Kalefeld") == ""
