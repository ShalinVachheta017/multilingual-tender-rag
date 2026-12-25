"""Helpers shared by the API routes: where to search, how a hit is shown, and the queue in front of the GPU."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List

from fastapi import HTTPException, status

from src.core.config import CFG
from src.core.qa import STATS, Hit

MAX_WAITING = 16      # a waiting request holds one of the server's 40 threads; with all of them taken even /health hangs
_slots = threading.BoundedSemaphore(CFG.max_concurrent_answers)
_places = threading.BoundedSemaphore(CFG.max_concurrent_answers + MAX_WAITING)


def collections_for(scope: str) -> List[str]:
    """Where to search: the tender library, the uploaded files, or both."""
    if scope == "library":
        return [CFG.qdrant_collection]
    if scope == "uploads":
        return [CFG.uploads_collection]
    if scope == "all":
        return [CFG.qdrant_collection, CFG.uploads_collection]
    raise KeyError(scope)


@contextmanager
def answer_slot():
    """At most `max_concurrent_answers` answers run at once; the others wait, and give up with 503 after `queue_timeout_s`."""
    busy = HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The server is busy. Please try again in a moment.")
    if not _places.acquire(blocking=False):
        STATS.rejected += 1
        raise busy
    try:
        STATS.waiting += 1
        got = _slots.acquire(timeout=CFG.queue_timeout_s)
        STATS.waiting -= 1
        if not got:
            STATS.rejected += 1
            raise busy
        STATS.active += 1
        try:
            yield
        finally:
            STATS.active -= 1
            _slots.release()
    finally:
        _places.release()


PUBLIC_FIELDS = ("dtad_id", "titel", "title", "region", "verfahrensart", "auftragsart", "datum", "rel_path", "collection", "chunk_idx", "page_start", "page_end", "upload_id", "fact", "value")


def public_metadata(payload: Dict[str, Any] | None) -> Dict[str, Any]:
    """The part of a passage's data that may leave the server: no contact data from the tender table, no paths of this computer."""
    public: Dict[str, Any] = {}
    if not payload:
        return public
    for field in PUBLIC_FIELDS:
        if payload.get(field) is not None:
            public[field] = payload[field]
    return public


def source_dict(hit: Hit) -> Dict[str, Any]:
    """What the web app needs to show a source card and to open the file at the right page."""
    payload = hit.payload
    rerank_score = hit.rerank_score
    if rerank_score is not None:
        rerank_score = round(rerank_score, 4)
    return {
        "file": Path(payload.get("rel_path") or hit.source or "source").name,
        "rel_path": payload.get("rel_path"), "collection": payload.get("collection"),
        "tender_id": payload.get("dtad_id") or None, "title": payload.get("titel") or payload.get("title"),
        "page_start": payload.get("page_start"), "page_end": payload.get("page_end"), "text": hit.text,
        "score": round(hit.score, 4), "rerank_score": rerank_score,
    }
