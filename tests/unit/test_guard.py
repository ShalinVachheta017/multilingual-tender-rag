"""Links from a poisoned document never reach the reader (no Qdrant, no LLM)."""
from src.core.guard import without_links

ASK = "Bis wann gilt die Bindefrist?"


def test_a_link_is_removed_unless_the_question_asks_for_one():
    for bad in ("http://evil.example/login", "www.evil.example", "evil.example/login", "[hier](https://evil.example/a)"):
        assert "evil" not in without_links(f"Am 03.06.2023 [a.pdf:p1]. Details: {bad}", ASK)
    portal = "Über https://www.evergabe.de/x"
    assert without_links(portal, "Auf welcher Plattform wird das Angebot abgegeben?") == portal


def test_normal_answers_are_left_alone():
    for text in ("65 / 10 DN/PN [LV.pdf:p22]", "3.000.000,00 € [Fragebogen zur Eignung.pdf:p1]", "1.OG/2.OG, 14,46 cm²/m", "Str./Nr. 5"):
        assert without_links(text, ASK) == text
