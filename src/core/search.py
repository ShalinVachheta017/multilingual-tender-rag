"""Retrieval: dense (Qdrant) + BM25, fused with Reciprocal Rank Fusion (RRF).

Every search function returns objects with `.id`, `.score` and `.payload`.
"""
from __future__ import annotations

import logging
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Dict, List, Optional, Sequence

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels
from sentence_transformers import SentenceTransformer

from .config import CFG

logger = logging.getLogger(__name__)

@dataclass
class ScoredHit:
    """A search result that did not come straight from a Qdrant vector search (e.g. a BM25 hit)."""
    id: Any
    score: float
    payload: Dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Shared resources (created once)
# ---------------------------------------------------------------------------

# Two questions may run at once, but the models are shared: their tokenizers fail with "Already borrowed" when two threads
# use them, and lru_cache alone would let both threads load a second copy. Everything that touches a model holds this lock.
MODEL_LOCK = threading.RLock()


@lru_cache(maxsize=1)
def _client() -> QdrantClient:
    return QdrantClient(url=CFG.qdrant_url, prefer_grpc=False, timeout=60.0)


def in_own_thread(make):
    """Load a model in a thread that ends afterwards. The memory of an unloaded model only goes back to Windows when the thread
    that loaded it is gone: loaded by a worker thread, it stayed (1.4 GB after one upload)."""
    with ThreadPoolExecutor(1) as pool:
        return pool.submit(make).result()


@lru_cache(maxsize=1)
def _embedder() -> SentenceTransformer:
    """The embedding model (BGE-M3). Loaded once."""
    import torch
    if CFG.embed_on_gpu and torch.cuda.is_available():
        device = "cuda"
        number_type = torch.float16
    else:
        device = "cpu"
        number_type = torch.bfloat16
    # Half the memory of full precision, and the same vectors to three digits. On the processor bfloat16 is also twice as fast.

    def load():
        return SentenceTransformer(CFG.embed_model, revision=CFG.embed_revision,
                                   trust_remote_code=CFG.embed_trust_remote_code, device=device,
                                   model_kwargs={"dtype": number_type})

    return in_own_thread(load)


@lru_cache(maxsize=16)
def _check_collection(collection: str) -> None:
    """Fail early if the collection is missing or built with a different vector size.

    An exception is not cached, so this retries until Qdrant and the collection exist.
    """
    info = _client().get_collection(collection)  # raises if missing
    size = info.config.params.vectors.size
    if size != CFG.embed_dim:
        raise RuntimeError(
            f"Collection '{collection}' has vector size {size}, "
            f"but the embedding model gives {CFG.embed_dim}. Rebuild the index."
        )


def collection_ready(collection: str) -> bool:
    """True if the collection exists and holds points (an upload collection does not exist before the first upload).

    Raises when Qdrant does not answer: an outage must be an error, never "not found in the documents".
    """
    client = _client()
    return client.collection_exists(collection) and bool(client.get_collection(collection).points_count)


def index_version(collections) -> str:
    """Changes whenever a collection gets or loses points: part of every cache key."""
    parts = []
    for name in sorted(collections):
        try:
            count = _client().get_collection(name).points_count
            parts.append(f"{name}:{count}")
        except Exception:
            parts.append(f"{name}:missing")
    return "|".join(parts)


# ---------------------------------------------------------------------------
# Query helpers
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def known_tender_ids() -> frozenset:
    """Tender ids = the folder names under extract_dir (one folder per tender)."""
    try:
        ids = []
        for path in CFG.extract_dir.iterdir():
            if path.is_dir() and path.name.isdigit():
                ids.append(path.name)
        return frozenset(ids)
    except OSError:
        return frozenset()


def detect_tender_id(query: str) -> Optional[str]:
    """Return the 8-digit tender id in the query, or None.

    Accepted: "DTAD-ID 20046891", "Tender ...", "Vergabe ...", just the number, or any 8-digit number
    that is a known tender, e.g. "... (20047432)". Dates like 20230406 are not tenders.
    """
    match = re.search(r"(?:DTAD-ID|Tender|Vergabe)\s*(\d{8})", query, re.IGNORECASE)
    if match:
        return match.group(1)
    if re.fullmatch(r"\d{8}", query.strip()):
        return query.strip()
    known = known_tender_ids()
    for number in re.findall(r"(?<!\d)(\d{8})(?!\d)", query):
        if number in known:
            return number
    return None


@lru_cache(maxsize=1000)
def _embed_cached(text: str) -> tuple:
    with MODEL_LOCK:
        vectors = _embedder().encode([CFG.embed_query_prefix + text], normalize_embeddings=True, convert_to_numpy=True)
    numbers = []
    for value in vectors[0]:
        numbers.append(float(value))
    return tuple(numbers)                    # a tuple, so the cached value cannot be changed by a caller


def embed_query(text: str) -> List[float]:
    """Embed a user query (cached, so repeated questions are instant)."""
    return list(_embed_cached(text))


def detect_tender_ids(query: str) -> List[str]:
    """Every tender named in the query, in order ("which ends later: 20046977 or 20046645?")."""
    known = known_tender_ids()
    found = []
    for number in re.findall(r"(?<!\d)(\d{8})(?!\d)", query):
        if number in known and number not in found:
            found.append(number)
    if found:
        return found
    first = detect_tender_id(query)          # "Tender 12345678" also counts when the folder is unknown
    if first:
        return [first]
    return []


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

def search_dense(query_text: str, limit: Optional[int] = None, min_score: Optional[float] = None,
                 collection: Optional[str] = None, tender_id: Optional[str] = None):
    """Vector search in Qdrant. A tender id in the query limits the search to that tender: another tender must not answer for it."""
    collection = collection or CFG.qdrant_collection
    _check_collection(collection)
    limit = int(limit or CFG.topk_candidate)
    query_vector = embed_query(query_text)

    tender_id = tender_id or detect_tender_id(query_text)
    if tender_id:
        same_tender = qmodels.FieldCondition(key="dtad_id", match=qmodels.MatchValue(value=tender_id))
        result = _client().query_points(
            collection_name=collection,
            query=query_vector,
            query_filter=qmodels.Filter(must=[same_tender]),
            limit=limit,
            with_payload=True,
        ).points
        if result or collection != CFG.uploads_collection:   # uploaded documents carry no tender id
            return result

    result = _client().query_points(
        collection_name=collection, query=query_vector, limit=limit, with_payload=True
    ).points
    if min_score is None:
        threshold = CFG.min_score
    else:
        threshold = float(min_score)
    if threshold <= 0:
        return result
    good = []
    for point in result:
        if point.score is not None and point.score >= threshold:
            good.append(point)
    return good


def rrf(result_sets: List[Sequence], k: int = 60) -> list:
    """Reciprocal Rank Fusion: merge ranked lists (items need `.id`) into one ranked list.

    Each list gives an item 1 / (k + place) points. The scores of the lists are not used.
    """
    scores: Dict[str, float] = {}
    items: Dict[str, Any] = {}
    for results in result_sets:
        for place, item in enumerate(results, start=1):
            point_id = str(item.id)
            if point_id not in scores:
                scores[point_id] = 0.0
                items[point_id] = item
            scores[point_id] += 1.0 / (k + place)

    def points_of(item):
        return scores[str(item.id)]

    return sorted(items.values(), key=points_of, reverse=True)


def search_keywords(query_text: str, limit: int, collection: Optional[str] = None, tender_id: Optional[str] = None) -> List[ScoredHit]:
    """BM25 search, then fetch the matching points (text + payload) from Qdrant."""
    from .hybrid_search import search_bm25

    collection = collection or CFG.qdrant_collection
    if collection == CFG.uploads_collection:
        tender_id = None                                    # uploaded documents carry no tender id (as in search_dense)
    bm25 = search_bm25(query_text, top_k=limit, collection=collection, tender_id=tender_id)  # [(point_id, score), ...] best first
    if not bm25:
        return []
    wanted_ids = []
    for point_id, score in bm25:
        wanted_ids.append(point_id)
    points = {}
    for point in _client().retrieve(collection_name=collection, ids=wanted_ids, with_payload=True):
        points[str(point.id)] = point
    # Keep BM25's order (Qdrant's retrieve() does not).
    hits = []
    for point_id, score in bm25:
        if str(point_id) in points:
            hits.append(ScoredHit(id=point_id, score=score, payload=points[str(point_id)].payload or {}))
    return hits


def search_hybrid(query_text: str, limit: Optional[int] = None, collection: Optional[str] = None, tender_id: Optional[str] = None):
    """Dense + BM25, fused with RRF. If BM25 is unavailable, returns dense results only."""
    limit = int(limit or CFG.topk_candidate)
    dense = search_dense(query_text, limit=limit, collection=collection, tender_id=tender_id)
    tender_id = tender_id or detect_tender_id(query_text)   # a question about one tender must not be answered from another one
    try:
        bm25 = search_keywords(query_text, limit, collection, tender_id)
    except Exception as e:
        logger.warning("BM25 failed, using dense only: %s", e)
        return dense[:limit]
    if not bm25:
        return dense[:limit]
    return rrf([dense, bm25])[:limit]
