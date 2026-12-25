"""The CPU half of indexing: read each PDF (OCR for scanned pages), cut it into chunks, and keep the result.

One PDF becomes one plain, JSON-able record, so the result can be saved to a file once and embedded many times
(different models, different experiments) without reading or OCR-ing the PDFs again.

Lives in its own light module so worker processes can import it without loading torch.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Iterator, List, Optional

from .chunking import PageAwareChunker
from .formats import SUFFIXES, read_pages
from .io import PDFLoader, clean_text

_loader: Optional[PDFLoader] = None


def init_worker() -> None:
    """Each worker runs Tesseract; keep Tesseract itself to one thread so workers do not fight over cores."""
    os.environ["OMP_THREAD_LIMIT"] = "1"


def prepare_record(pdf: Path, base: Path, size: int, overlap: int) -> dict:
    """Read, OCR and chunk one PDF. Never raises: a problem is reported in the record's "error" field.

    The first folder under `base` is the tender id (see ZipIngestor).
    """
    global _loader
    pdf, base = Path(pdf), Path(base)
    rel = pdf.relative_to(base)
    tender_id = ""
    if len(rel.parts) > 1:
        tender_id = rel.parts[0]
    record = {
        "tender_id": tender_id,
        "rel_path": rel.as_posix(),
        "doc_hash": "",
        "ocr_pages": 0,
        "ocr_failed": 0,
        "ocr_page_numbers": [],
        "chunks": [],
        "error": None,
    }
    try:
        record["doc_hash"] = hashlib.sha1(pdf.read_bytes()).hexdigest()

        # 1. Read the pages.
        if pdf.suffix.lower() in SUFFIXES:          # Word, Excel, GAEB: no OCR, "pages" are parts
            pages = read_pages(pdf)
            for page in pages:
                page.text = clean_text(page.text)
        else:
            if _loader is None:
                _loader = PDFLoader()
            ocr_before = _loader.ocr_stats["attempted"]
            failed_before = _loader.ocr_stats["failed"]
            pages = _loader.load_pages(pdf)
            record["ocr_pages"] = _loader.ocr_stats["attempted"] - ocr_before
            record["ocr_failed"] = _loader.ocr_stats["failed"] - failed_before
            for page in pages:
                if page.meta.get("used_ocr"):
                    record["ocr_page_numbers"].append(page.page_number)

        # 2. Cut them into chunks.
        for chunk in PageAwareChunker(size, overlap).split(pages):
            record["chunks"].append({"chunk_idx": chunk.chunk_index, "page_start": chunk.page_start,
                                     "page_end": chunk.page_end, "text": chunk.text})
    except Exception as e:  # noqa: BLE001
        record["error"] = f"{type(e).__name__}: {e}"
    return record


def read_records(path: Path, tenders: Optional[List[str]] = None) -> Iterator[dict]:
    """Read the saved records (one JSON object per line), optionally only for some tenders."""
    with Path(path).open(encoding="utf-8") as f:
        for line in f:
            record = json.loads(line)
            if not tenders or record["tender_id"] in tenders:
                yield record
