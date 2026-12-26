"""One check per bug found in the review of 26 Dec 2026."""
from unittest.mock import MagicMock

import pytest

from src.api import common
from src.core import across, retrieval, search, uploads
from src.core.config import CFG
from src.core.guard import without_links
from src.core.hybrid_search import BM25Index
from src.core.textmatch import contains


def test_a_date_in_front_of_a_time_is_found_and_numbers_are_not_cut():
    assert contains("Angebotsfrist: 18.04.2023, 11:00 Uhr", "18.04.2023")
    assert contains("Angebotsfrist: 18.04.2023, 11:00 Uhr", "11:00 Uhr")
    assert contains("bis 06.04. 2023 (12 Uhr)", "06.04.2023")
    assert contains("Saugseite 65 / 10 DN/PN", "65/10")
    assert not contains("Summe 1.500 Euro", "500 Euro")
    assert not contains("am 18.04.2023", "8.04.2023")


@pytest.fixture
def manager(monkeypatch, tmp_path):
    monkeypatch.setattr(CFG, "uploads_dir", tmp_path)
    client = MagicMock()
    monkeypatch.setattr(search, "_client", lambda: client)
    made = uploads.UploadManager()
    monkeypatch.setattr(made, "_rebuild_keywords", lambda: None)
    return made, client, tmp_path


def _job():
    return {"id": "j", "filename": "a.pdf", "status": "queued", "chunks": 0, "doc_id": None}


def test_a_re_upload_keeps_the_indexed_copy_even_when_qdrant_fails(manager):
    made, client, folder = manager
    data = b"%PDF-1.7 x"
    doc_id = __import__("hashlib").sha1(data).hexdigest()[:12]
    (folder / doc_id).mkdir()
    (folder / doc_id / "a.pdf").write_bytes(data)
    client.upsert.side_effect = TimeoutError
    job = _job()
    made._process(job, data)
    assert job["status"] == "ready" and job["doc_id"] == doc_id and (folder / doc_id / "a.pdf").exists()
    client.delete.assert_not_called()


def test_an_upload_cut_off_by_a_stop_is_removed_at_the_next_start(manager):
    made, client, folder = manager
    (folder / "0123456789ab").mkdir()
    (folder / "0123456789ab" / uploads.UNFINISHED).touch()
    assert made.recover() == 1
    assert not (folder / "0123456789ab").exists()
    client.delete.assert_called_once()


def test_deleting_an_unknown_upload_says_so(manager):
    made, client, _ = manager
    client.count.return_value.count = 0
    assert made.delete("000000000000") is False


def test_too_many_waiting_requests_get_503_at_once(monkeypatch):
    monkeypatch.setattr(common, "_places", __import__("threading").BoundedSemaphore(1))
    with common.answer_slot():
        with pytest.raises(common.HTTPException) as busy:
            with common.answer_slot():
                pass
    assert busy.value.status_code == 503


def test_keyword_search_returns_only_the_asked_tender_best_first():
    index = BM25Index()
    index.build_index([{"id": "a", "text": "Frist Frist Frist", "metadata": {"dtad_id": "1"}},
                       {"id": "b", "text": "Frist Beton", "metadata": {"dtad_id": "2"}},
                       {"id": "c", "text": "Beton Stahl", "metadata": {"dtad_id": "2"}},
                       {"id": "d", "text": "Holz Glas", "metadata": {}},
                       {"id": "e", "text": "Sand Kies", "metadata": {}}])
    assert [i for i, _ in index.search("Frist")] == ["a", "b"]
    assert [i for i, _ in index.search("Frist", tender_id="2")] == ["b"]


def test_bare_links_are_removed_unless_asked_for():
    assert "evil.example" not in without_links("Siehe evil.example für Details", "Bis wann gilt die Bindefrist?")
    assert without_links("info@stadt.de", "What is the e-mail?") == "info@stadt.de"
    assert without_links("Die Datei a.pdf", "Welche Datei?") == "Die Datei a.pdf"


def test_the_road_filter_finds_compounds_that_end_in_strasse():
    road = next(written for asked, written in across.TRADES if asked.search("road works"))
    for title in ("Ausbau der Bundesstraße B3", "Kreisstraße K12", "Kreisstrasse K12"):
        assert road.search(across._fold(title)), title


def test_a_passage_found_for_two_tenders_is_listed_once(monkeypatch):
    upload = MagicMock(id="u", score=1.0, payload={"text": "upload passage"})
    monkeypatch.setattr(retrieval, "detect_tender_ids", lambda q: ["11111111", "22222222"])
    monkeypatch.setattr(retrieval, "collection_ready", lambda name: True)
    monkeypatch.setattr(retrieval, "search_hybrid", lambda *a, **k: [upload])
    cfg = CFG.model_copy(update={"dual_query": False, "use_rerank": False, "use_facts": False, "use_hybrid": True})
    hits = retrieval.retrieve_candidates("compare", cfg, collections=[CFG.uploads_collection])
    assert [h.text for h in hits] == ["upload passage"]


@pytest.mark.parametrize("collection, expected", [(CFG.uploads_collection, None), (CFG.qdrant_collection, "11111111")])
def test_keyword_search_filters_by_tender_only_in_the_library(monkeypatch, collection, expected):
    asked = {}
    monkeypatch.setattr("src.core.hybrid_search.search_bm25", lambda q, **kwargs: asked.update(kwargs) or [])
    search.search_keywords("Frist", 5, collection, "11111111")
    assert asked["tender_id"] == expected
