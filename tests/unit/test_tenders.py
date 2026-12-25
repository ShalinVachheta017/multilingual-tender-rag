"""The tender list, a tender's files, and a PDF page as a picture."""
import pymupdf
import pytest

from tests.unit.test_serving import make_client


@pytest.fixture
def site(monkeypatch, tmp_path):
    import pandas as pd

    from src.core import facts, tenders
    client, headers, cfg = make_client(monkeypatch, tmp_path)
    for name in ("metadata", "state"):
        (tmp_path / name).mkdir()
        monkeypatch.setattr(cfg, f"{name}_dir", tmp_path / name)
    pd.DataFrame([{"dtad_id": 20040001, "titel": "Neubau Salzlager", "vergabestelle_komplett": "Gemeinde Dornstadt\nKirchplatz 2, 89160 Dornstadt\nTel. 07348 1",
                   "region": "89160 Dornstadt", "auftragsart": "Bauauftrag (VOB)", "e_mail": "private@example.org"},
                  {"dtad_id": 20040002, "titel": "No documents delivered"}]).to_excel(cfg.metadata_path, index=False)
    folder = cfg.extract_dir / "20040001" / "sub"
    folder.mkdir(parents=True)
    with pymupdf.open() as doc:
        doc.new_page().insert_text((72, 400), "Die Bindefrist endet am 03.06.2023 um 12 Uhr.")
        doc.new_page().insert_text((72, 72), "Seite zwei")
        doc.save(folder / "offer.pdf")
    (folder / "tool.exe").write_bytes(b"MZ")
    line = {"field": "binding", "quote": "Bindefrist endet am 03.06.2023", "rel_path": "20040001/sub/offer.pdf", "page_start": 1, "page_end": 1}
    facts.facts_path(cfg.qdrant_collection).write_text(__import__("json").dumps({"20040001": [{**line, "value": "03.06.2023"}]}), encoding="utf-8")
    tenders._all.cache_clear()
    yield client, headers, cfg
    tenders._all.cache_clear()


def test_tender_list_and_details(site):
    client, h, _ = site
    assert client.get("/api/v1/tenders").status_code == 401
    r = client.get("/api/v1/tenders", headers=h)
    (only,) = r.json()["tenders"]                                   # a tender without documents is not offered
    assert (only["title"], only["issuer"], only["kind"]) == ("Neubau Salzlager", "Gemeinde Dornstadt", "construction")
    assert only["dates"]["binding"]["value"] == "03.06.2023" and "submission" not in only["dates"]
    assert "private@example.org" not in r.text
    one = client.get("/api/v1/tenders/20040001", headers=h).json()
    assert one["files"] == [{"name": "offer.pdf", "rel_path": "20040001/sub/offer.pdf"}]
    for bad in ("20040002", "20049999", "..", "%2e%2e"):
        assert client.get(f"/api/v1/tenders/{bad}", headers=h).status_code in (404, 200) and "files" not in client.get(f"/api/v1/tenders/{bad}", headers=h).text


def test_page_picture_marks_the_quote_and_stays_in_its_folder(site, monkeypatch):
    client, h, cfg = site

    def no_ocr(page):                  # the test page has little text, so OCR is tried; without Tesseract (CI) it must still show
        raise RuntimeError("tesseract is not installed")
    monkeypatch.setattr("src.core.textmatch._ocr_words", no_ocr)
    ask = {"collection": cfg.qdrant_collection, "rel_path": "20040001/sub/offer.pdf"}
    marked = client.get("/api/v1/page", headers=h, params={**ask, "page": 1, "quote": "Bindefrist endet am 03.06.2023"})
    assert marked.content.startswith(b"\x89PNG") and marked.headers["X-Pages"] == "2" and 0.4 < float(marked.headers["X-Highlight-Top"]) < 0.55
    plain = client.get("/api/v1/page", headers=h, params={**ask, "page": 9})
    assert plain.headers["X-Page"] == "2" and plain.headers["X-Highlight-Top"] == ""           # past the end: the last page
    assert client.get("/api/v1/page", headers=h, params={**ask, "rel_path": "../secret.txt"}).status_code == 404
    assert client.get("/api/v1/page", headers=h, params={**ask, "rel_path": "1/a.pdf"}).status_code == 422    # damaged file
    assert client.get("/api/v1/page", params=ask).status_code == 401
