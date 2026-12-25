"""
FastAPI Main Application
Zero-cost production-ready RAG API with security and monitoring.
"""

from contextlib import asynccontextmanager
from pathlib import Path
import threading
import time
import logging

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

WARM = {"done": False, "failed": []}


@asynccontextmanager
async def lifespan(app):
    """Load the models in the background at start, so the first user does not wait for them."""
    def warm():
        from src.core.qa import warm_up
        from src.core.uploads import UPLOADS
        try:
            UPLOADS.recover()
        except Exception as e:  # noqa: BLE001   Qdrant may not be up yet: the next start tries again
            logger.warning("cleaning up unfinished uploads failed: %s", e)
        seconds = warm_up()                              # model name -> load time, None when it failed
        failed = []
        for name, took in seconds.items():
            if took is None:
                failed.append(name)
        WARM.update(done=True, failed=failed)
        logger.info("warm-up done: %s", seconds)
    threading.Thread(target=warm, daemon=True, name="warm-up").start()
    yield


# Initialize FastAPI app
app = FastAPI(
    lifespan=lifespan,
    title="PageProof API",
    description="Multilingual document Q&A with the source page: hybrid search (BM25 + vectors), reranking, local LLM",
    version="2.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json"
)

# CORS middleware (configure for your frontend)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],  # the web app is served by this API itself
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Request timing middleware
@app.middleware("http")
async def add_process_time_header(request: Request, call_next):
    start_time = time.time()
    response = await call_next(request)
    process_time = time.time() - start_time
    response.headers["X-Process-Time"] = str(process_time)
    logger.info(f"{request.method} {request.url.path} - {response.status_code} - {process_time:.3f}s")
    return response

# Exception handler
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Global exception: {exc}", exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "Internal server error occurred"}
    )

# Health check endpoint
@app.get("/health", tags=["Health"])
def health_check():
    """Healthy when Qdrant answers. `points` is 0 before the tender library is indexed: uploads work without it."""
    from src.core.config import CFG
    from src.core.search import _client
    try:
        points = 0
        if _client().collection_exists(CFG.qdrant_collection):
            points = _client().get_collection(CFG.qdrant_collection).points_count or 0
    except Exception as e:
        logger.warning("health check: Qdrant does not answer: %s", e)
        return JSONResponse(status_code=503, content={"status": "unhealthy", "detail": "Qdrant does not answer."})
    return {"status": "healthy", "service": "pageproof-api", "collection": CFG.qdrant_collection, "points": points,
            "models_loaded": WARM["done"], "failed_to_load": WARM["failed"]}

@app.get("/", include_in_schema=False)
def root():
    return RedirectResponse("/app/")


# Include routers
from src.api.routes import chat, documents, search, tenders  # noqa: E402
app.include_router(search.router, prefix="/api/v1", tags=["Search"])
app.include_router(chat.router, prefix="/api/v1", tags=["Chat"])
app.include_router(documents.router, prefix="/api/v1", tags=["Documents"])
app.include_router(tenders.router, prefix="/api/v1", tags=["Tenders"])

# The web app: plain HTML, CSS and JavaScript, no build step
WEB = Path(__file__).resolve().parents[2] / "ui" / "web"
if WEB.exists():
    app.mount("/app", StaticFiles(directory=str(WEB), html=True), name="web")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "src.api.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
