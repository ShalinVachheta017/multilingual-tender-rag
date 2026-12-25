"""Helpers shared by the API routes: where to search, how a hit is shown, and the queue in front of the GPU."""
from __future__ import annotations

import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, List

from fastapi import HTTPException, status

from src.core.config import CFG
from src.core.qa import STATS, Hit

_slots = threading.BoundedSemaphore(CFG.max_concurrent_answers)


def collections_for(scope: str) -> List[str]:
    return {"library": [CFG.qdrant_collection], "uploads": [CFG.uploads_collection],
            "all": [CFG.qdrant_collection, CFG.uploads_collection]}[scope]


@contextmanager
def answer_slot():
    """At most `max_concurrent_answers` answers run at once; the others wait, and give up with 503 after `queue_timeout_s`."""
    STATS.waiting += 1
    got = _slots.acquire(timeout=CFG.queue_timeout_s)
    STATS.waiting -= 1
    if not got:
        STATS.rejected += 1
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "The server is busy. Please try again in a moment.")
    STATS.active += 1
    try:
        yield
    finally:
        STATS.active -= 1
        _slots.release()


PUBLIC_FIELDS = ("dtad_id", "titel", "title", "region", "verfahrensart", "auftragsart", "datum", "rel_path", "collection", "chunk_idx", "page_start", "page_end", "upload_id", "fact", "value")


def public_metadata(payload: Dict[str, Any] | None) -> Dict[str, Any]:
    """The part of a passage's data that may leave the server: no contact data from the tender table, no paths of this computer."""
    return {k: payload[k] for k in PUBLIC_FIELDS if payload and payload.get(k) is not None}


def source_dict(hit: Hit) -> Dict[str, Any]:
    """What the web app needs to show a source card and to open the file at the right page."""
    pl = hit.payload
    start, end = pl.get("page_start"), pl.get("page_end")
    return {
        "file": Path(pl.get("rel_path") or hit.source or "source").name,
        "rel_path": pl.get("rel_path"), "collection": pl.get("collection"),
        "tender_id": pl.get("dtad_id") or None, "title": pl.get("titel") or pl.get("title"),
        "page_start": start, "page_end": end, "text": hit.text,
        "score": round(hit.score, 4), "rerank_score": None if hit.rerank_score is None else round(hit.rerank_score, 4),
    }
