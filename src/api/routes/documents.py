"""Upload documents, list and delete them, open a source file, and show the server's state."""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, Response

from src.api.common import STATS
from src.api.security import check_rate_limit, verify_api_key
from src.core.config import CFG
from src.core.qa import CACHE
from src.core.search import _client
from src.core.textmatch import highlight_pdf, render_page
from src.core.uploads import UPLOADS, UploadError

logger = logging.getLogger(__name__)
router = APIRouter(dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])


@router.post("/documents", status_code=status.HTTP_202_ACCEPTED, summary="Upload a document",
             description="Send the file as the raw request body: POST /api/v1/documents?filename=offer.pdf. "
                         "Reading, OCR and indexing run in the background; poll /documents/jobs/{id}.")
async def upload(request: Request, filename: str):
    limit = CFG.upload_max_mb * 1024 * 1024
    if int(request.headers.get("content-length") or 0) > limit:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"The file is larger than {CFG.upload_max_mb} MB.")
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"The file is larger than {CFG.upload_max_mb} MB.")
    try:
        return await run_in_threadpool(UPLOADS.submit, filename, bytes(data))     # it asks Qdrant, which may be slow
    except UploadError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))


@router.get("/documents", summary="List uploaded documents")
def list_documents():
    return {"documents": UPLOADS.list_documents()}


@router.get("/documents/jobs/{job_id}", summary="Progress of an upload")
def job(job_id: str):
    j = UPLOADS.job(job_id)
    if j is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown upload.")
    return j


@router.delete("/documents/{doc_id}", summary="Delete an uploaded document")
def delete_document(doc_id: str):
    try:
        if not UPLOADS.delete(doc_id):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown document.")
    except UploadError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(e))
    return {"deleted": doc_id}


def _stored_file(collection: str, rel_path: str) -> Path:
    base = {CFG.qdrant_collection: CFG.extract_dir, CFG.uploads_collection: CFG.uploads_dir}.get(collection)
    if base is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown collection.")
    if rel_path.startswith(("/", "\\")) or Path(rel_path).drive:      # before resolve(): it would contact a UNC host
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found.")
    path = (base / rel_path).resolve()
    if not path.is_relative_to(base.resolve()) or not path.is_file():   # no ../ escapes, only real files under the base folder
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found.")
    return path


@router.get("/source", summary="Open a source file", description="The original file of a source. With `quote` and `page` a PDF comes back with the quote marked in yellow; "
                         "the X-Highlight-Page header says on which page (0: the quote was not found, nothing is marked)")
def source(collection: str, rel_path: str, quote: str = Query("", max_length=2500), page: int = Query(0, ge=0), page_end: int = Query(0, ge=0)):
    path = _stored_file(collection, rel_path)
    media = "application/octet-stream"
    if path.suffix.lower() == ".pdf":
        media = "application/pdf"
    if quote and page and media == "application/pdf":
        try:
            data, found = highlight_pdf(path, quote, page, page_end)
            return Response(data, media_type=media, headers={"X-Highlight-Page": str(found or 0)})
        except Exception as e:  # noqa: BLE001   the highlight is an extra: the reader still gets the original file
            logger.warning("Highlighting failed for %s: %s", rel_path, e)
    return FileResponse(path, media_type=media, filename=path.name, content_disposition_type="inline")


@router.get("/page", summary="One page of a PDF as a picture", description="With `quote` the passage is marked in yellow and the page it stands on is shown. "
                       "Headers: X-Page, X-Pages, X-Highlight-Top (0 to 1, how far down the page the mark starts; empty when nothing is marked)")
def page_image(collection: str, rel_path: str, page: int = Query(1, ge=1), page_end: int = Query(0, ge=0), quote: str = Query("", max_length=2500)):
    path = _stored_file(collection, rel_path)
    if path.suffix.lower() != ".pdf":
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Only PDF pages can be shown here.")
    try:
        png, shown, pages, top = render_page(path, page, quote, page_end)
    except Exception as e:  # noqa: BLE001   a damaged file must not look like a server fault
        logger.warning("Page %s of %s could not be drawn: %s", page, rel_path, e)
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "This page could not be shown. Open the file instead.")
    highlight_top = ""
    if top is not None:
        highlight_top = f"{top:.3f}"
    headers = {"X-Page": str(shown), "X-Pages": str(pages), "X-Highlight-Top": highlight_top, "Cache-Control": "private, max-age=600"}
    return Response(png, media_type="image/png", headers=headers)


@router.get("/info", summary="What the server is running and how it is doing")
def info():
    def points(name: str) -> int:
        try:
            return int(_client().get_collection(name).points_count or 0)
        except Exception:
            return 0

    model = None
    if CFG.use_llm:
        model = CFG.llm_model
    reranker = None
    if CFG.use_rerank:
        reranker = CFG.reranker_model
    library = {"collection": CFG.qdrant_collection, "chunks": points(CFG.qdrant_collection)}
    uploads = {"collection": CFG.uploads_collection, "chunks": points(CFG.uploads_collection),
               "ready": points(CFG.uploads_collection) > 0, "max_mb": CFG.upload_max_mb,
               "types": sorted(["pdf", "docx", "xlsx", "xlsm", "x83"])}
    return {"name": "PageProof", "model": model, "embedder": CFG.embed_model, "reranker": reranker,
            "library": library, "uploads": uploads,
            "cache": CACHE.stats(), "latency": STATS.summary(), "max_concurrent_answers": CFG.max_concurrent_answers}


@router.post("/cache/clear", summary="Empty the answer cache")
def clear_cache():
    return {"cleared": CACHE.clear()}
