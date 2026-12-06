"""Upload documents, list and delete them, open a source file, and show the server's state."""
from __future__ import annotations


from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import FileResponse

from src.api.common import STATS
from src.api.security import check_rate_limit, verify_api_key
from src.core.config import CFG
from src.core.qa import CACHE
from src.core.search import collection_ready, _client
from src.core.uploads import UPLOADS, UploadError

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
        return UPLOADS.submit(filename, bytes(data))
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


@router.get("/source", summary="Open a source file", description="The original PDF or file of a source card; add #page=N in the browser")
def source(collection: str, rel_path: str):
    base = {CFG.qdrant_collection: CFG.extract_dir, CFG.uploads_collection: CFG.uploads_dir}.get(collection)
    if base is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Unknown collection.")
    path = (base / rel_path).resolve()
    if not path.is_relative_to(base.resolve()) or not path.is_file():   # no ../ escapes, only real files under the base folder
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found.")
    media = "application/pdf" if path.suffix.lower() == ".pdf" else "application/octet-stream"
    return FileResponse(path, media_type=media, filename=path.name, content_disposition_type="inline")


@router.get("/info", summary="What the server is running and how it is doing")
def info():
    def points(name: str) -> int:
        try:
            return int(_client().get_collection(name).points_count or 0)
        except Exception:
            return 0
    return {"name": "PageProof", "model": CFG.llm_model, "embedder": CFG.embed_model, "reranker": CFG.reranker_model if CFG.use_rerank else None,
            "library": {"collection": CFG.qdrant_collection, "chunks": points(CFG.qdrant_collection)},
            "uploads": {"collection": CFG.uploads_collection, "chunks": points(CFG.uploads_collection), "ready": collection_ready(CFG.uploads_collection),
                        "max_mb": CFG.upload_max_mb, "types": sorted(["pdf", "docx", "xlsx", "xlsm", "x83"])},
            "cache": CACHE.stats(), "latency": STATS.summary(), "max_concurrent_answers": CFG.max_concurrent_answers}


@router.post("/cache/clear", summary="Empty the answer cache")
def clear_cache():
    return {"cleared": CACHE.clear()}
