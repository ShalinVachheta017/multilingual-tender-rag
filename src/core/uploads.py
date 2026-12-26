"""Documents uploaded in the web app: validate, read (OCR for scans), embed and store in their own collection.

Uploads never touch the tender library: they go to `CFG.uploads_collection`, with their own keyword index, and a
question chooses where to search (library, uploads or both). One worker thread processes uploads one after the other,
because the GPU is shared with answering. Every change clears the answer cache.
"""
from __future__ import annotations

import hashlib
import logging
import re
import shutil
import threading
import time
import uuid
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from qdrant_client.http import models as qmodels

from .config import CFG
from .formats import SUFFIXES as OTHER_SUFFIXES
from .hybrid_search import rebuild_bm25_index
from .io import PDF_LOCK
from .prepare import prepare_record

logger = logging.getLogger(__name__)

ALLOWED = {".pdf"} | (OTHER_SUFFIXES - {".docm"})           # .docm (macro Word) is not readable by python-docx
ZIP_BASED = {".docx", ".xlsx", ".xlsm"}
DOC_ID = re.compile(r"^[0-9a-f]{12}$")
UNFINISHED = ".incomplete"      # in the document's folder while it is being indexed: a restart removes what still has it
MAX_PENDING = 5                 # waiting files are held in memory, up to upload_max_mb each
MAX_PAGES = 1000
MAX_UNZIPPED = 500 * 1024 * 1024


class UploadError(ValueError):
    """The upload is refused; the message is safe to show to the user."""


def safe_name(filename: str) -> str:
    """A file name without folders and odd characters."""
    name = Path(re.sub(r"[^\w.\- ]", "_", Path(filename or "").name).strip(" ."))
    if not name.name:
        return "document"
    return name.stem[:110].strip(" .") + name.suffix[:10]


def validate(filename: str, head: bytes, size: int) -> str:
    """Check name, type and size before anything is written. Returns the cleaned file name."""
    name = safe_name(filename)
    suffix = Path(name).suffix.lower()
    if suffix not in ALLOWED:
        raise UploadError(f"File type {suffix or '(none)'} is not supported. Allowed: {', '.join(sorted(ALLOWED))}")
    if size <= 0:
        raise UploadError("The file is empty.")
    if size > CFG.upload_max_mb * 1024 * 1024:
        raise UploadError(f"The file is larger than {CFG.upload_max_mb} MB.")
    if suffix == ".pdf" and not head.startswith(b"%PDF"):
        raise UploadError("This does not look like a PDF file.")
    if suffix in ZIP_BASED and not head.startswith(b"PK"):
        raise UploadError(f"This does not look like a {suffix} file.")
    if suffix == ".x83" and b"<" not in head[:200]:
        raise UploadError("This does not look like a GAEB X83 (XML) file.")
    return name


def _check_size(path: Path) -> None:
    """Refuse a file that would take hours or all the memory to read (thousands of pages, a zip bomb)."""
    suffix = path.suffix.lower()
    if suffix in ZIP_BASED:
        try:
            with zipfile.ZipFile(path) as archive:
                unpacked = sum(info.file_size for info in archive.infolist())
        except zipfile.BadZipFile:
            raise UploadError(f"This {suffix} file is damaged.")
        if unpacked > MAX_UNZIPPED:
            raise UploadError("The file unpacks to more than 500 MB.")
    if suffix == ".pdf":
        import pymupdf
        try:
            with PDF_LOCK, pymupdf.open(path) as doc:
                pages = len(doc)
        except Exception:
            return                  # a damaged PDF: the reader reports it with its own message
        if pages > MAX_PAGES:
            raise UploadError(f"The file has more than {MAX_PAGES} pages.")


class UploadManager:
    def __init__(self) -> None:
        self.jobs: Dict[str, Dict[str, Any]] = {}
        self._lock = threading.Lock()
        self._index_lock = threading.RLock()     # a delete and the worker must not rewrite the indexes at the same time
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="upload")

    # ---------- public API ----------
    def submit(self, filename: str, data: bytes) -> Dict[str, Any]:
        name = validate(filename, data[:512], len(data))
        with self._lock:
            pending = sum(j["status"] in ("queued", "running") for j in self.jobs.values())
        if pending >= MAX_PENDING:
            raise UploadError("Too many uploads are waiting. Try again when one has finished.")
        if len(self.list_documents()) + pending >= CFG.upload_max_documents:
            raise UploadError(f"At most {CFG.upload_max_documents} uploaded documents. Delete one first.")
        job = {"id": uuid.uuid4().hex[:12], "filename": name, "status": "queued", "stage": "waiting", "progress": 0.0,
               "chunks": 0, "ocr_pages": 0, "error": None, "warning": None, "doc_id": None, "created": time.time()}
        with self._lock:
            self.jobs[job["id"]] = job
            self._drop_old_jobs()
        self._pool.submit(self._process, job, data)
        return dict(job)

    def _drop_old_jobs(self) -> None:
        """Keep the last 50 finished jobs. Call only while holding the lock."""
        finished = []
        for job in self.jobs.values():
            if job["status"] in ("ready", "failed"):
                finished.append(job)

        def created(job):
            return job["created"]

        for old in sorted(finished, key=created)[:-50]:
            self.jobs.pop(old["id"], None)

    def job(self, job_id: str) -> Dict[str, Any] | None:
        with self._lock:
            if job_id not in self.jobs:
                return None
            return dict(self.jobs[job_id])          # a copy, so nobody changes it from outside

    def list_documents(self) -> List[Dict[str, Any]]:
        """One entry per uploaded document, newest first."""
        from .search import _client
        client = _client()
        if not client.collection_exists(CFG.uploads_collection):
            return []
        docs: Dict[str, Dict[str, Any]] = {}
        for point in self._all_points(with_payload=["upload_id", "title", "uploaded_at", "page_end"]):
            payload = point.payload or {}
            upload_id = payload.get("upload_id", "?")
            if upload_id not in docs:
                docs[upload_id] = {"id": payload.get("upload_id"), "name": payload.get("title"), "chunks": 0,
                                   "pages": 0, "uploaded_at": payload.get("uploaded_at")}
            docs[upload_id]["chunks"] += 1
            docs[upload_id]["pages"] = max(docs[upload_id]["pages"], int(payload.get("page_end") or 0))

        def uploaded_at(doc):
            return doc.get("uploaded_at") or ""

        return sorted(docs.values(), key=uploaded_at, reverse=True)

    @staticmethod
    def _all_points(with_payload):
        """Every stored passage of the uploads, 500 at a time."""
        from .search import _client
        offset = None
        while True:
            points, offset = _client().scroll(CFG.uploads_collection, limit=500, offset=offset,
                                              with_payload=with_payload, with_vectors=False)
            yield from points
            if offset is None:
                break

    def delete(self, doc_id: str) -> bool:
        from .qa import CACHE
        from .search import _client
        if not DOC_ID.match(doc_id):
            raise UploadError("Invalid document id.")
        with self._lock:
            if any(j["doc_id"] == doc_id and j["status"] in ("queued", "running") for j in self.jobs.values()):
                raise UploadError("This document is still being indexed. Delete it when it is ready.")
        folder = CFG.uploads_dir / doc_id
        with self._index_lock:
            indexed = _client().collection_exists(CFG.uploads_collection) and self._is_indexed(doc_id)
            if not indexed and not folder.exists():
                return False
            if indexed:
                self._forget(doc_id)
                self._rebuild_keywords()
            shutil.rmtree(folder, ignore_errors=True)
        CACHE.clear()
        return True

    def recover(self) -> int:
        """Remove what a stop in the middle of indexing left behind. Call at start, before any upload. Returns how many."""
        from .search import _client
        broken = [m.parent for m in CFG.uploads_dir.glob(f"*/{UNFINISHED}")]
        if not broken:
            return 0
        with self._index_lock:
            exists = _client().collection_exists(CFG.uploads_collection)
            for folder in broken:
                if exists:
                    self._forget(folder.name)
                shutil.rmtree(folder, ignore_errors=True)
                logger.warning("removed the unfinished upload %s", folder.name)
            self._rebuild_keywords()
        return len(broken)

    @staticmethod
    def _is_indexed(doc_id: str) -> bool:
        from .search import _client
        return bool(_client().count(CFG.uploads_collection, count_filter=UploadManager._of(doc_id)).count)

    @staticmethod
    def _of(doc_id: str) -> "qmodels.Filter":
        return qmodels.Filter(must=[qmodels.FieldCondition(key="upload_id", match=qmodels.MatchValue(value=doc_id))])

    @staticmethod
    def _forget(doc_id: str) -> None:
        """Remove every passage of one uploaded document from the index."""
        from .search import _client
        _client().delete(CFG.uploads_collection, wait=True,
                         points_selector=qmodels.FilterSelector(filter=UploadManager._of(doc_id)))

    # ---------- the worker ----------
    def _update(self, job: Dict[str, Any], **fields: Any) -> None:
        with self._lock:
            job.update(fields)

    def _process(self, job: Dict[str, Any], data: bytes) -> None:
        try:
            self._index(job, data)
        except Exception as e:  # noqa: BLE001
            logger.exception("upload failed")
            if job["doc_id"]:             # never an earlier, good copy: _index returns early for that. A half-indexed document must not be cited, and its file must not stay behind
                try:
                    if job["chunks"]:
                        self._forget(job["doc_id"])
                    shutil.rmtree(CFG.uploads_dir / job["doc_id"], ignore_errors=True)
                except Exception as again:  # noqa: BLE001
                    logger.warning("could not remove the failed upload: %s", again)
            if isinstance(e, UploadError):
                message = str(e)
            else:
                message = f"{type(e).__name__}: {e}"
            self._update(job, status="failed", stage="failed", error=message)

    def _index(self, job: Dict[str, Any], data: bytes) -> None:
        """Save the file, read it, embed it, store it, rebuild the keyword index."""
        import torch

        from .qa import CACHE
        from .search import MODEL_LOCK, _client, _embedder

        # 1. Save the file. The id comes from the content, so the same file gets the same id.
        doc_id = hashlib.sha1(data).hexdigest()[:12]
        folder = CFG.uploads_dir / doc_id
        client = _client()
        if (not (folder / UNFINISHED).exists() and folder.exists()
                and client.collection_exists(CFG.uploads_collection) and self._is_indexed(doc_id)):
            self._update(job, status="ready", stage="ready", progress=1.0, doc_id=doc_id,
                         warning="This file was already added.")
            return
        folder.mkdir(parents=True, exist_ok=True)
        self._update(job, status="running", stage="reading (OCR runs on scanned pages)", progress=0.05, doc_id=doc_id)
        (folder / UNFINISHED).touch()
        path = folder / job["filename"]
        path.write_bytes(data)
        _check_size(path)

        # 2. Read and chunk it.
        record = prepare_record(path, CFG.uploads_dir, CFG.chunk_size, CFG.chunk_overlap)
        if record["error"]:
            raise UploadError(f"The file could not be read: {record['error']}")
        chunks = record["chunks"]
        if not chunks:
            raise UploadError("No readable text was found in this file.")
        if record.get("ocr_failed"):
            self._update(job, warning=f"{record['ocr_failed']} scanned page(s) could not be read and cannot be searched.")
        self._update(job, stage="embedding", progress=0.2, chunks=len(chunks), ocr_pages=record["ocr_pages"])

        # 3. Embed the chunks and store them.
        if not client.collection_exists(CFG.uploads_collection):
            client.create_collection(CFG.uploads_collection, vectors_config=qmodels.VectorParams(
                size=int(CFG.embed_dim), distance=qmodels.Distance.COSINE))
            client.create_payload_index(CFG.uploads_collection, "upload_id", qmodels.PayloadSchemaType.KEYWORD)
        with MODEL_LOCK:
            embedder = _embedder()
        self._forget(doc_id)      # the same file under a new name, or the rest of a failed upload
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        batch = max(8, int(CFG.embed_batch_size))
        if torch.cuda.is_available():
            device = "cuda"
        else:
            device = "cpu"
        try:
            for start in range(0, len(chunks), batch):
                part = chunks[start:start + batch]
                texts = []
                for chunk in part:
                    texts.append(CFG.embed_doc_prefix + (chunk["text"] or ""))
                with MODEL_LOCK:                # one batch at a time, so questions get their turn
                    vectors = embedder.encode(texts, batch_size=int(CFG.embed_batch_size), normalize_embeddings=True,
                                              convert_to_numpy=True, show_progress_bar=False, device=device)
                points = []
                for chunk, vector in zip(part, vectors):
                    payload = {"dtad_id": "", "upload_id": doc_id, "title": job["filename"], "kind": "upload", "uploaded_at": now,
                               "source_path": str(path), "rel_path": record["rel_path"], "chunk_idx": chunk["chunk_idx"],
                               "page_start": chunk["page_start"], "page_end": chunk["page_end"], "doc_hash": record["doc_hash"],
                               "text": (chunk["text"] or "")[:1500]}
                    point_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{record['rel_path']}|{record['doc_hash']}|{chunk['chunk_idx']}"))
                    points.append(qmodels.PointStruct(id=point_id, vector=[float(x) for x in vector], payload=payload))
                client.upsert(CFG.uploads_collection, wait=True, points=points)
                self._update(job, progress=0.2 + 0.7 * min(1.0, (start + batch) / len(chunks)))
        finally:        # 4. Give the graphics card back to the answer model, also when a batch failed.
            if device == "cuda" and not CFG.embed_on_gpu:
                with MODEL_LOCK:                # questions load a fresh one into main memory, so the card is free again
                    _embedder.cache_clear()
                    del embedder
                    torch.cuda.empty_cache()

        # 5. Keyword index, and forget old cached answers.
        self._update(job, stage="building the keyword index", progress=0.95)
        self._rebuild_keywords()
        CACHE.clear()
        (folder / UNFINISHED).unlink(missing_ok=True)
        self._update(job, status="ready", stage="ready", progress=1.0)

    def _rebuild_keywords(self) -> None:
        from .search import _client
        with self._index_lock:
            docs = []
            if _client().collection_exists(CFG.uploads_collection):
                for point in self._all_points(with_payload=["text"]):
                    text = (point.payload or {}).get("text", "")
                    if text:
                        docs.append({"id": str(point.id), "text": text, "metadata": {}})
            rebuild_bm25_index(CFG.uploads_collection, docs)


UPLOADS = UploadManager()
