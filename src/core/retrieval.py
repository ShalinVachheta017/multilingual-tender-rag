"""From a question to the passages that may answer it: language, translation, search, reranking and routing.

    hits = retrieve_candidates(question)

Routing: a question naming two or more tenders searches each of them; a question about a deadline gets the stored key
fact (facts.py) as its first source; everything else is hybrid search plus the reranker.
"""
from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from functools import lru_cache
from itertools import zip_longest
from typing import Any, Dict, List, Optional, Sequence

from langdetect import DetectorFactory, detect

from . import facts
from .config import CFG
from .llm import client, llm_options
from .search import MODEL_LOCK, _embedder, collection_ready, detect_tender_ids, in_own_thread, rrf, search_dense, search_hybrid

logger = logging.getLogger(__name__)
DetectorFactory.seed = 0   # langdetect is random by default: the same question could change language between two calls


@dataclass
class Hit:
    text: str
    score: float
    payload: Dict[str, Any]
    page: Optional[int] = None
    source: str = ""
    rerank_score: Optional[float] = None  # 0..1 from the reranker; None when it did not run


def _to_hit(point) -> Hit:
    payload = point.payload or {}
    return Hit(
        text=(payload.get("text") or payload.get("chunk_text") or "")[:2000],
        score=float(point.score or 0.0),
        payload=payload,
        page=payload.get("page_start") or payload.get("page"),
        source=payload.get("source_path") or payload.get("source") or "",
    )


_QUOTED = re.compile(r'[„“”"«»][^„“”"«»]*[„“”"«»]')


_GERMAN = re.compile(r"\b(?:der|die|das|den|dem|des|ist|sind|wie|wer|wo|wann|wieviel\w*|welche\w*|und|oder|ein\w*|für|mit|bei|bis|zu[mr]?|auf|wird|werden|muss|müssen|gibt|es|nicht|kein\w*)\b", re.I)
_ENGLISH = re.compile(r"\b(?:the|is|are|how|who|where|when|what|which|and|or|an?|for|with|by|until|to|of|on|must|there|does|do|not)\b", re.I)


def language_of(text: str) -> str:
    """Language of the question itself. Quoted titles are ignored: a German tender title made an English question "German"."""
    own_words = _QUOTED.sub(" ", text)
    german, english = len(_GERMAN.findall(own_words)), len(_ENGLISH.findall(own_words))
    if german != english:       # the small words decide; langdetect took "Wie tief ist die Fuge?" for English
        return "de" if german > english else "en"
    try:
        return "de" if detect(own_words if re.search(r"[^\W\d_]", own_words) else text) == "de" else "en"
    except Exception:
        return "de"


def _translate_to_de(text: str) -> str:
    """Translate to German with the local LLM; empty when that fails."""
    try:
        prompt = ("Übersetze exakt ins Deutsche. Erhalte Namen, Zahlen, Fachbegriffe. "
                  "Nicht zusammenfassen oder umformulieren.\n\nTEXT:\n" + text + "\n\nDEUTSCH:")
        out = client().chat(model=CFG.llm_model, messages=[{"role": "user", "content": prompt}],
                          options=llm_options(temperature=0.0, num_predict=160), keep_alive=CFG.llm_keep_alive)
        return out["message"]["content"].strip()
    except Exception as e:
        logger.warning("Translation with the answer model failed: %s", e)
        return ""


@lru_cache(maxsize=1)
def _translator():
    import torch
    from transformers import MarianMTModel, MarianTokenizer
    source = {"pretrained_model_name_or_path": CFG.translate_model, "revision": CFG.translate_revision}
    device = "cuda" if torch.cuda.is_available() else "cpu"
    return MarianTokenizer.from_pretrained(**source), MarianMTModel.from_pretrained(**source).eval().to(device)


@lru_cache(maxsize=512)
def _small_translation(text: str) -> str:
    with MODEL_LOCK:
        tokenizer, model = _translator()
        # Curly quotes made this model write dots until its limit. Titles go back in as asked: it also "corrects" German titles.
        batch = tokenizer([_QUOTED.sub(lambda m: f'"{m[0][1:-1]}"', text)], return_tensors="pt", truncation=True).to(model.device)
        out = model.generate(**batch, num_beams=4, max_new_tokens=2 * batch["input_ids"].shape[1] + 10)
    german, titles = tokenizer.decode(out[0], skip_special_tokens=True), _QUOTED.findall(text)
    if len(_QUOTED.findall(german)) == len(titles):
        keep = iter(titles)
        return _QUOTED.sub(lambda _: next(keep), german)
    return " ".join([german, *titles])


def german_question(text: str, cfg=CFG) -> str:
    """The question in German: as asked, or translated by the answer model, or by the small model when that one is off or down."""
    if language_of(text) == "de":
        return text
    if cfg.use_llm and (german := _translate_to_de(text)):
        return german
    try:
        return _small_translation(text)
    except Exception as e:
        logger.warning("Translation to German failed, using the original question: %s", e)
        return text


def closest_lines(question: str, texts: Sequence[str], size: int = 4) -> tuple[int, str]:
    """(index of the text, its `size` neighbouring lines that fit the question best), judged by the reranker. Raises when it is unavailable."""
    windows = []
    for n, text in enumerate(texts):
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        windows += [(n, " ".join(lines[i:i + size])[:900]) for i in range(max(1, len(lines) - size + 1)) if lines]
    scores = rerank_scores([(question, w) for _, w in windows], batch_size=32, max_length=256)
    return max(zip(scores, windows), key=lambda x: x[0])[1]


@lru_cache(maxsize=1)
def _reranker():
    import torch
    from FlagEmbedding import FlagReranker

    class WordTable(torch.nn.Module):
        """Half of the model (512 MB) is its table of word vectors. Looked up in main memory it gives the same scores and leaves the
        graphics card to the rest: next to Ollama, Windows gives this program only about 1.2 GB there, and above that everything
        is 15 times slower or worse (measured 25 Dec 2026 on an 8 GB card)."""

        def __init__(self, table):
            super().__init__()
            self.kept = [table.half()]      # in a list, so that model.to("cuda") does not move it

        def forward(self, ids):
            return self.kept[0](ids.cpu()).to(ids.device)

    def load():
        reranker = FlagReranker(CFG.reranker_model, use_fp16=torch.cuda.is_available())
        if torch.cuda.is_available():
            embeddings = reranker.model.base_model.embeddings
            embeddings.word_embeddings = WordTable(embeddings.word_embeddings)
            reranker.model.half()
        return reranker
    return in_own_thread(load)


_idle: Optional[threading.Timer] = None


def rerank_scores(pairs: List[tuple], **options) -> List[float]:
    """0..1 for each (question, text). After `gpu_idle_minutes` without a question the search models are unloaded."""
    global _idle
    with MODEL_LOCK:
        if _idle:
            _idle.cancel()
        try:
            return _reranker().compute_score(pairs, normalize=True, **options)
        finally:
            _idle = threading.Timer(60 * CFG.gpu_idle_minutes, _unload)
            _idle.daemon = True
            _idle.start()


def _unload() -> None:
    """Ollama does the same for the answer model (`llm_keep_alive`)."""
    import gc

    import torch
    with MODEL_LOCK:
        if threading.current_thread() is _idle:     # not when a new question came in while waiting for the lock
            for model in (_reranker, _embedder, _translator):
                model.cache_clear()
            gc.collect()
            torch.cuda.empty_cache()


def _rerank(question: str, hits: List[Hit], cfg) -> List[Hit]:
    """Blend reranker score and search score, keep the best `rerank_keep`. On failure keep the search order."""
    hits = hits[: int(cfg.rerank_candidates)]   # the cross-encoder is the slow step: score only the best of the pool
    try:
        scores = rerank_scores([(question, h.text[:1800]) for h in hits], batch_size=int(cfg.rerank_batch), max_length=512)
    except Exception as e:
        logger.warning("Reranker unavailable, keeping search order: %s", e)
        return hits
    for h, s in zip(hits, scores):
        h.rerank_score = float(s)
    # The search score cannot be blended raw: a keyword-only hit carries a BM25 score (10 or more), a vector hit a
    # cosine (below 1), so a keyword hit used to drown the reranker. The search position (1 at the top, falling to 0) is on one scale.
    w = float(cfg.rerank_weight)
    position = {id(h): 1.0 - i / len(hits) for i, h in enumerate(hits)}
    blended = sorted(hits, key=lambda h: w * h.rerank_score + (1.0 - w) * position[id(h)], reverse=True)
    return blended[: int(cfg.rerank_keep)]


def _resolve_collections(collections: Optional[Sequence[str]], cfg) -> List[str]:
    """None = the main collection, exactly as the evaluation uses it. A list = only the ones that exist and hold points."""
    if not collections:
        return [cfg.qdrant_collection]
    return [c for c in dict.fromkeys(collections) if collection_ready(c)]


def retrieve_candidates(user_text: str, cfg=CFG, limit: Optional[int] = None,
                        timings: Optional[Dict[str, float]] = None,
                        collections: Optional[Sequence[str]] = None) -> List[Hit]:
    """Search deep (`topk_candidate` candidates), optionally also with a German translation, rerank, then cut to `limit` (default `final_k`).

    `collections` picks where to search (the tender library, the uploads, or both: the lists are fused with RRF).
    Pass a dict as `timings` to get the seconds spent in each stage.
    """
    t = timings if timings is not None else {}
    limit = int(limit or cfg.final_k)          # how many hits the caller gets back
    pool = max(int(cfg.topk_candidate), limit)  # how many candidates are searched and reranked
    search = search_hybrid if cfg.use_hybrid else search_dense
    names = _resolve_collections(collections, cfg)
    if not names:
        t.update(translate=0.0, search=0.0, rerank=0.0)
        return []

    t0 = time.perf_counter()
    queries = [user_text]
    if cfg.force_german_retrieval or cfg.dual_query:
        german = german_question(user_text, cfg)
        queries = [user_text, german] if cfg.dual_query else [german]
    t["translate"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    tender_ids = detect_tender_ids(user_text)
    # Route: a comparison of tenders searches each one on its own, so one tender cannot push the other out.
    # The id comes from the question as asked, so a translation that garbles it cannot open the search to every tender.
    groups = tender_ids or [None]
    share = cfg if len(groups) == 1 else cfg.model_copy(update={"rerank_candidates": cfg.rerank_candidates // len(groups)})
    found = [_search_all(search, queries, names, pool // len(groups), tid) for tid in groups]
    t["search"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    is_id_lookup = bool(re.fullmatch(r"\d{8}", user_text.strip()))  # an exact id needs no reranking
    if cfg.use_rerank and not is_id_lookup:
        # The documents are German: the reranker scored an English question near 0 on the right page (0.2 instead of 0.77 for q14).
        found = [_rerank(queries[-1], hits, share) if hits else [] for hits in found]
    hits = [h for row in zip_longest(*found) for h in row if h is not None]   # the tenders take turns
    t["rerank"] = time.perf_counter() - t0
    # Route: a question about a stored deadline gets that line first.
    if cfg.use_facts and cfg.qdrant_collection in names:
        hits = _fact_hits(user_text, tender_ids, cfg.qdrant_collection) + hits
    return hits[:limit]


def _search_all(search, queries: List[str], names: List[str], pool: int, tender_id: Optional[str]) -> List[Hit]:
    """Every query in every collection, fused into one list with RRF."""
    result_sets, origin = [], {}
    only = {"tender_id": tender_id} if tender_id else {}
    for name in names:
        for q in dict.fromkeys(queries):  # drops a duplicate query
            points = search(q, pool, collection=name, **only)
            result_sets.append(points)
            origin.update({str(p.id): name for p in points})
    points = result_sets[0] if len(result_sets) == 1 else rrf(result_sets)[:pool]
    hits = [_to_hit(p) for p in points]
    for h, p in zip(hits, points):
        h.payload = {**h.payload, "collection": origin.get(str(p.id), names[0])}
    return hits


def _fact_hits(question: str, tender_ids: List[str], collection: str) -> List[Hit]:
    """Stored key facts as sources: the line as written in the document, with its file and page."""
    hits = []
    for f in facts.facts_for(question, tender_ids, collection):
        label = facts.FIELDS[f["field"]]["label"]
        hits.append(Hit(text=f"{label} {f['value']}\n{f['quote']}", score=1.0, page=f["page_start"], source=f["rel_path"],
                        payload={"fact": f["field"], "value": f["value"], "dtad_id": f["tender_id"], "rel_path": f["rel_path"], "collection": collection,
                                 "page_start": f["page_start"], "page_end": f["page_end"], "text": f["quote"]}))
    return hits
