from src.core.io import clean_text


def test_joins_split_word_but_keeps_list_hyphen():
    assert clean_text("die Binde-\nfrist endet") == "die Bindefrist endet"
    assert clean_text("Bau- und\nLieferleistungen") == "Bau- und\nLieferleistungen"
    assert clean_text("Bau-\nund Planung") == "Bau-\nund Planung"


def test_fixes_ligatures_spaces_and_junk():
    assert clean_text("eﬃzient und\x00 gut") == "effizient und gut"


def test_removes_leaders_and_page_lines_only():
    out = clean_text("Name ............ Datum\nSeite 2 von 5\nBetrag 1.234,56 €  bis 03.06.2023")
    assert "..." not in out and "Seite 2" not in out
    assert "1.234,56 € bis 03.06.2023" in out


def test_keeps_german_text_unchanged():
    s = "Straßenbau für Köln: Bürgschaft über 5 % der Auftragssumme."
    assert clean_text(s) == s
