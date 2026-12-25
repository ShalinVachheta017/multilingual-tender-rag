"""Chat routes: a full JSON answer, or the same answer streamed as server-sent events."""
from __future__ import annotations

import json
import logging
import threading
import time

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

from src.api.common import answer_slot, collections_for, public_metadata, source_dict
from src.api.models.requests import ChatRequest
from src.api.models.responses import ChatResponse, Document, ErrorResponse
from src.api.security import check_rate_limit, verify_api_key
from src.core.qa import STATS, answer, answer_stream, warm_up

logger = logging.getLogger(__name__)
router = APIRouter()

ERRORS = {401: {"model": ErrorResponse, "description": "Invalid API key"},
          429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
          503: {"model": ErrorResponse, "description": "Busy, or the API key is not configured"}}


@router.post("/chat", response_model=ChatResponse, responses=ERRORS, summary="Ask a question",
             description="Answer from the documents with sources, or say it is not in the documents",
             dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])
def chat(request: ChatRequest):  # plain def: FastAPI runs it in a thread, so a slow answer does not block other requests
    start = time.time()
    try:
        with answer_slot():
            result = answer(request.query, limit=request.top_k, collections=collections_for(request.scope), use_cache=request.use_cache)
        STATS.add(result.timings, result.cached, result.refused)

        sources = []
        for hit in result.hits:
            source_id = f"{hit.payload.get('rel_path') or 'unknown'}#{hit.payload.get('chunk_idx', '')}"
            sources.append(Document(id=source_id, content=hit.text, score=hit.score, metadata=public_metadata(hit.payload)))
        confidence = None
        if result.hits:
            confidence = result.hits[0].rerank_score      # how well the best passage fits the question

        return ChatResponse(query=request.query, answer=result.text, sources=sources,
                            confidence=confidence, refused=result.refused,
                            citations=result.citations, verified=result.verified,
                            cached=result.cached, timings=_rounded(result.timings),
                            process_time=time.time() - start)
    except HTTPException:
        raise
    except Exception as e:
        logger.error("Chat error: %s", e, exc_info=True)
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "The question could not be answered. Details are in the server log.")


def _rounded(timings: dict) -> dict:
    """Seconds per stage, 3 digits."""
    rounded = {}
    for stage, seconds in timings.items():
        rounded[stage] = round(seconds, 3)
    return rounded


_waking = threading.Lock()


@router.post("/wake", status_code=202, summary="Load the models", description="The web app calls this when somebody starts to type: after a pause the models are not in memory",
             dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])
def wake():
    def load():
        try:
            warm_up()
        finally:
            _waking.release()
    if _waking.acquire(blocking=False):
        threading.Thread(target=load, daemon=True, name="wake").start()
    return {"status": "loading"}


def _event(name: str, data: dict) -> str:
    return f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post("/chat/stream", responses=ERRORS, summary="Ask a question, streamed",
             description="Server-sent events: `sources` (as soon as retrieval is done), then `token` pieces, then `done` with timings",
             dependencies=[Depends(verify_api_key), Depends(check_rate_limit)])
def chat_stream(request: ChatRequest):
    def events():
        try:
            with answer_slot():
                for event in answer_stream(request.query, limit=request.top_k, collections=collections_for(request.scope),
                                           use_cache=request.use_cache):
                    if event["type"] == "sources":
                        found = []
                        for hit in event["hits"]:
                            found.append(source_dict(hit))
                        yield _event("sources", {"sources": found})
                    elif event["type"] == "token":
                        yield _event("token", {"text": event["text"]})
                    else:
                        result = event["answer"]
                        STATS.add(result.timings, result.cached, result.refused)
                        yield _event("done", {"text": result.text, "citations": result.citations, "verified": result.verified,
                                              "refused": result.refused, "reason": result.reason, "cached": result.cached,
                                              "timings": _rounded(result.timings)})
        except HTTPException as e:
            yield _event("error", {"status": e.status_code, "detail": e.detail})
        except Exception as e:  # noqa: BLE001
            logger.error("Stream error: %s", e, exc_info=True)
            yield _event("error", {"status": 500, "detail": "The question could not be answered. Details are in the server log."})

    stream = events()      # closed at the end: a reader who leaves early must give the answer slot back at once
    return StreamingResponse(stream, background=BackgroundTask(stream.close), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
