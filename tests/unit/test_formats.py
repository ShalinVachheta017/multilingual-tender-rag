"""The non-PDF readers turn files into numbered parts with readable text."""
from src.core.formats import read_pages, read_x83

GAEB = """<?xml version="1.0" encoding="UTF-8"?>
<GAEB xmlns="http://www.gaeb.de/GAEB_DA_XML/DA83/3.2"><Award><BoQ><BoQBody>
 <BoQCtgy RNoPart="01"><LblTx><p>Instandsetzung Betonfugen</p></LblTx><BoQBody><Itemlist>
  <Item RNoPart="0001"><Qty>40.000</Qty><QU>d</QU><Description><p>Zulage für Nachtarbeit</p></Description></Item>
  <Item RNoPart="0002"><Qty>120.5</Qty><QU>m</QU><Description><p>Fugen ausräumen</p></Description></Item>
 </Itemlist></BoQBody></BoQCtgy>
</BoQBody></BoQ></Award></GAEB>"""


def test_gaeb_items_keep_number_quantity_unit_and_heading(tmp_path):
    f = tmp_path / "lv.X83"
    f.write_text(GAEB, encoding="utf-8")
    pages = read_x83(f)
    text = pages[0].text
    assert pages[0].page_number == 1
    assert "## 01 Instandsetzung Betonfugen" in text
    assert "Pos. 01.0001 | 40.000 d | Zulage für Nachtarbeit" in text
    assert "120.5 m" in text


def test_xlsx_one_part_per_sheet(tmp_path):
    openpyxl = __import__("pytest").importorskip("openpyxl")
    wb = openpyxl.Workbook()
    wb.active.title = "Preise"
    wb.active.append(["Position", "Menge", "Einheit"])
    wb.active.append(["Fugen ausräumen", 120.5, "m"])
    wb.create_sheet("Leer")
    f = tmp_path / "preise.xlsx"
    wb.save(f)
    pages = read_pages(f)
    assert len(pages) == 1                                   # the empty sheet is skipped
    assert "Tabelle: Preise" in pages[0].text and "Fugen ausräumen | 120.5 | m" in pages[0].text
