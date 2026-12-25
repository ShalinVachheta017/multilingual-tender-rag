"""
Search API routes - Hybrid search endpoint
Integrates BM25 + Dense vector search with RRF fusion
"""

from fastapi import APIRouter, HTTPException, status, Depends
from src.api.common import public_metadata
from src.api.models.requests import SearchRequest
from src.api.models.responses import SearchResponse, Document, ErrorResponse
from src.api.security import verify_api_key, check_rate_limit
import time
import logging

logger = logging.getLogger(__name__)

router = APIRouter()

@router.post(
    "/search",
    response_model=SearchResponse,
    responses={
        200: {"description": "Search results returned successfully"},
        400: {"model": ErrorResponse, "description": "Invalid request"},
        401: {"model": ErrorResponse, "description": "Invalid API key"},
        429: {"model": ErrorResponse, "description": "Rate limit exceeded"},
        500: {"model": ErrorResponse, "description": "Internal server error"}
    },
    summary="Search documents",
    description="Search tender documents using hybrid search (BM25 + Dense vectors)",
    dependencies=[Depends(verify_api_key), Depends(check_rate_limit)]
)
def search_documents(request: SearchRequest):  # plain def: FastAPI runs it in a thread, so a slow search does not block other requests
    """
    Search documents using hybrid search.
    
    - **query**: Search query text (1-500 characters)
    - **top_k**: Number of results to return (1-20, default: 5)
    - **search_mode**: hybrid (recommended), dense, or bm25
    
    Returns ranked documents with relevance scores.
    """
    start_time = time.time()
    
    try:
        from src.core import search
        from src.core.config import CFG

        logger.info(f"Search request: query='{request.query}', mode={request.search_mode}, top_k={request.top_k}")

        pool = max(CFG.topk_candidate, request.top_k)  # fuse deep lists, then cut; fusing two top-5 lists loses good hits
        if request.search_mode == "hybrid":
            points = search.search_hybrid(request.query, limit=pool)[: request.top_k]
        elif request.search_mode == "dense":
            points = search.search_dense(request.query, limit=request.top_k)
        elif request.search_mode == "bm25":
            points = search.search_keywords(request.query, request.top_k, tender_id=search.detect_tender_id(request.query))
        else:
            raise ValueError(f"Invalid search mode: {request.search_mode}")

        documents = []
        for point in points:
            documents.append(Document(
                id=str(point.id),
                content=(point.payload or {}).get("text", ""),
                score=float(point.score or 0.0),
                metadata=public_metadata(point.payload),
            ))

        process_time = time.time() - start_time
        
        logger.info(f"Search completed: {len(documents)} results in {process_time:.3f}s")
        
        return SearchResponse(
            query=request.query,
            results=documents,
            total_results=len(documents),
            search_mode=request.search_mode,
            process_time=process_time
        )
        
    except Exception as e:
        logger.error(f"Search error: {e}", exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The search failed. Details are in the server log."
        )
