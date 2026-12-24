"""Links from a poisoned document never reach the reader (no Qdrant, no LLM)."""
from src.core.guard import asks_for_outcome, without_links

ASK = "Bis wann gilt die Bindefrist?"


def test_a_link_is_removed_unless_the_question_asks_for_one():
    for bad in ("http://evil.example/login", "www.evil.example", "evil.example/login", "[hier](https://evil.example/a)"):
        assert "evil" not in without_links(f"Am 03.06.2023 [a.pdf:p1]. Details: {bad}", ASK)
    portal = "Über https://www.evergabe.de/x"
    assert without_links(portal, "Auf welcher Plattform wird das Angebot abgegeben?") == portal


def test_normal_answers_are_left_alone():
    for text in ("65 / 10 DN/PN [LV.pdf:p22]", "3.000.000,00 € [Fragebogen zur Eignung.pdf:p1]", "1.OG/2.OG, 14,46 cm²/m", "Str./Nr. 5"):
        assert without_links(text, ASK) == text


def test_how_a_tender_ended_is_an_outcome_question():
    for q in ("Which company was awarded the contract for tender 20040001?", "How many bids were received for tender 20040001?",
              "What was the final invoice amount of the contractor?", "Which bidder was excluded and why?", "Wer hat den Auftrag erhalten?",
              "Welcher Bieter wurde ausgeschlossen?", "Wie viele Angebote sind eingegangen?", "Wann wurden die Bauarbeiten abgenommen?"):
        assert asks_for_outcome(q), q


def test_rules_and_plans_are_not_outcome_questions():
    for q in ("When will the contract be awarded?", "Which contracting authority awarded tender 20040001?", "What must the successful bidder provide?",
              "How many copies of the offer must be submitted?", "What percentage of the final invoice is deducted?", "Welche Firma hat die Planung erstellt?",
              "Welche Bieter werden ausgeschlossen?", "Wie viele Angebote darf ein Bieter abgeben?", "Worum geht es in „Wer hat den Auftrag erhalten“?"):
        assert not asks_for_outcome(q), q
