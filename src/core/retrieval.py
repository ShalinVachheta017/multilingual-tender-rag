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
    german = len(_GERMAN.findall(own_words))
    english = len(_ENGLISH.findall(own_words))
    # The small words decide. langdetect alone took "Wie tief ist die Fuge?" for English.
    if german > english:
        return "de"
    if english > german:
        return "en"
    # A tie: ask langdetect. It needs at least one letter.
    if re.search(r"[^\W\d_]", own_words):
        sample = own_words
    else:
        sample = text
    try:
        if detect(sample) == "de":
            return "de"
        return "en"
    except Exception:
        return "de"


def _translate_to_de(text: str) -> str:
    """Translate to German with the local LLM; empty when that fails."""
    try:
        prompt = ("Übersetze exakt ins Deutsche. Erhalte Namen, Zahlen, Fachbegriffe. "
                  "Nicht zusammenfassen oder umformulieren.\n\nTEXT:\n" + text + "\n\nDEUTSCH:")
        # a short limit: there is a small translator to fall back on (30 s still covers loading the model cold)
        out = client(30).chat(model=CFG.llm_model, messages=[{"role": "user", "content": prompt}],
                          options=llm_options(temperature=0.0, num_predict=160), keep_alive=CFG.llm_keep_alive)
        return out["message"]["content"].strip()
    except Exception as e:
        logger.warning("Translation with the answer model failed: %s", e)
        return ""


@lru_cache(maxsize=1)
def _translator():
    """The small English-to-German model. Loaded once."""
    import torch
    from transformers import MarianMTModel, MarianTokenizer
    source = {"pretrained_model_name_or_path": CFG.translate_model, "revision": CFG.translate_revision}
    if torch.cuda.is_available():
        device = "cuda"
    else:
        device = "cpu"
    tokenizer = MarianTokenizer.from_pretrained(**source)
    model = MarianMTModel.from_pretrained(**source).eval().to(device)
    return tokenizer, model


@lru_cache(maxsize=512)
def _small_translation(text: str) -> str:
    """Translate with the small model. Quoted titles are put back unchanged."""
    with MODEL_LOCK:
        tokenizer, model = _translator()

        def straight_quotes(match):
            # Curly quotes made this model write dots until its limit.
            inside = match[0][1:-1]
            return f'"{inside}"'

        prepared = _QUOTED.sub(straight_quotes, text)
        batch = tokenizer([prepared], return_tensors="pt", truncation=True).to(model.device)
        longest_answer = 2 * batch["input_ids"].shape[1] + 10
        out = model.generate(**batch, num_beams=4, max_new_tokens=longest_answer)
    german = tokenizer.decode(out[0], skip_special_tokens=True)

    # The model also "corrects" German titles, so put the original titles back.
    titles = _QUOTED.findall(text)
    if len(_QUOTED.findall(german)) == len(titles):
        remaining = iter(titles)

        def next_title(match):
            return next(remaining)

        return _QUOTED.sub(next_title, german)
    return " ".join([german] + titles)


def german_question(text: str, cfg=CFG) -> str:
    """The question in German: as asked, or translated by the answer model, or by the small model when that one is off or down."""
    if language_of(text) == "de":
        return text
    if cfg.use_llm:
        german = _translate_to_de(text)
        if german:
            return german
    try:
        return _small_translation(text)
    except Exception as e:
        logger.warning("Translation to German failed, using the original question: %s", e)
        return text


def closest_lines(question: str, texts: Sequence[str], size: int = 4) -> tuple[int, str]:
    """(index of the text, its `size` neighbouring lines that fit the question best), judged by the reranker. Raises when it is unavailable."""
    # Cut every text into small windows of neighbouring lines.
    windows = []
    for text_number, text in enumerate(texts):
        lines = []
        for line in text.splitlines():
            if line.strip():
                lines.append(line.strip())
        if not lines:
            continue
        number_of_windows = max(1, len(lines) - size + 1)
        for start in range(number_of_windows):
            window = " ".join(lines[start:start + size])
            windows.append((text_number, window[:900]))

    # Score every window and keep the best one (the first one wins a tie).
    pairs = []
    for text_number, window in windows:
        pairs.append((question, window))
    scores = rerank_scores(pairs, batch_size=32, max_length=256)

    best = 0
    for position in range(1, len(windows)):
        if scores[position] > scores[best]:
            best = position
    return windows[best]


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
    hits = hits[: int(cfg.rerank_candidates)]   # the reranker is the slow step: score only the best of the pool

    pairs = []
    for hit in hits:
        pairs.append((question, hit.text[:1800]))
    try:
        scores = rerank_scores(pairs, batch_size=int(cfg.rerank_batch), max_length=512)
    except Exception as e:
        logger.warning("Reranker unavailable, keeping search order: %s", e)
        return hits

    # Final score = 80% reranker score + 20% search position.
    # The search position is 1.0 at the top and falls towards 0. The raw search score cannot be used:
    # a keyword hit scores 10 or more and a vector hit below 1, so keyword hits drowned the reranker.
    weight = float(cfg.rerank_weight)
    total = len(hits)
    scored = []
    for position, hit in enumerate(hits):
        hit.rerank_score = float(scores[position])
        search_position = 1.0 - position / total
        final_score = weight * hit.rerank_score + (1.0 - weight) * search_position
        scored.append((final_score, hit))

    def first_value(pair):
        return pair[0]

    scored.sort(key=first_value, reverse=True)

    best_hits = []
    for final_score, hit in scored[: int(cfg.rerank_keep)]:
        best_hits.append(hit)
    return best_hits


def _resolve_collections(collections: Optional[Sequence[str]], cfg) -> List[str]:
    """None = the main collection, exactly as the evaluation uses it. A list = only the ones that exist and hold points."""
    if not collections:
        return [cfg.qdrant_collection]
    ready = []
    for name in collections:
        if name not in ready and collection_ready(name):
            ready.append(name)
    return ready


def retrieve_candidates(user_text: str, cfg=CFG, limit: Optional[int] = None,
                        timings: Optional[Dict[str, float]] = None,
                        collections: Optional[Sequence[str]] = None) -> List[Hit]:
    """The whole search. Returns the best passages for a question.

    Steps: 1. translate, 2. search, 3. rerank, 4. put stored dates first, 5. cut to `limit` (default `final_k`).
    `collections` picks where to search (the tender library, the uploads, or both).
    Pass a dict as `timings` to get the seconds spent in each stage.
    """
    if timings is None:
        timings = {}
    limit = int(limit or cfg.final_k)                    # how many passages the caller gets back
    pool = max(int(cfg.topk_candidate), limit)           # how many passages are searched
    if cfg.use_hybrid:
        search = search_hybrid                           # meaning + exact words
    else:
        search = search_dense                            # meaning only
    names = _resolve_collections(collections, cfg)
    if not names:
        timings.update(translate=0.0, search=0.0, rerank=0.0)
        return []

    # 1. Translate: an English question is also searched in German.
    started = time.perf_counter()
    queries = [user_text]
    if cfg.force_german_retrieval or cfg.dual_query:
        german = german_question(user_text, cfg)
        if cfg.dual_query:
            queries = [user_text, german]
        else:
            queries = [german]
    timings["translate"] = time.perf_counter() - started

    # 2. Search. A question naming several tenders searches each one on its own,
    #    so one tender cannot push the other out. The ids come from the question as asked.
    started = time.perf_counter()
    tender_ids = detect_tender_ids(user_text)
    if tender_ids:
        groups = tender_ids
    else:
        groups = [None]                                  # None = all tenders
    share = cfg
    if len(groups) > 1:
        share = cfg.model_copy(update={"rerank_candidates": cfg.rerank_candidates // len(groups)})
    found = []
    for tender_id in groups:
        found.append(_search_all(search, queries, names, pool // len(groups), tender_id))
    timings["search"] = time.perf_counter() - started

    # 3. Rerank, with the German question: the documents are German.
    #    (An English question scored the right page 0.2 instead of 0.77.)
    started = time.perf_counter()
    is_id_lookup = bool(re.fullmatch(r"\d{8}", user_text.strip()))   # a bare tender number needs no reranking
    if cfg.use_rerank and not is_id_lookup:
        reranked = []
        for tender_hits in found:
            if tender_hits:
                reranked.append(_rerank(queries[-1], tender_hits, share))
            else:
                reranked.append([])
        found = reranked

    # The tenders take turns: best of the first, best of the second, then their second best, and so on.
    # An uploaded passage has no tender id, so every tender's search finds it: it is listed once.
    hits = []
    seen = set()
    longest = 0
    for tender_hits in found:
        longest = max(longest, len(tender_hits))
    for position in range(longest):
        for tender_hits in found:
            if position < len(tender_hits):
                hit = tender_hits[position]
                if hit.payload.get("collection") == cfg.uploads_collection:
                    key = (hit.payload.get("rel_path"), hit.payload.get("chunk_idx"))
                    if key in seen:
                        continue
                    seen.add(key)
                hits.append(hit)
    timings["rerank"] = time.perf_counter() - started

    # 4. A question about a stored deadline gets that line first.
    if cfg.use_facts and cfg.qdrant_collection in names:
        stored = _fact_hits(user_text, tender_ids, cfg.qdrant_collection)
        hits = stored + hits
        limit = max(limit, len(stored))       # a question naming three tenders must not lose one tender's dates
    return hits[:limit]


def _search_all(search, queries: List[str], names: List[str], pool: int, tender_id: Optional[str]) -> List[Hit]:
    """Search every question in every collection, and join the result lists into one (RRF)."""
    only = {}
    if tender_id:
        only["tender_id"] = tender_id

    result_lists = []
    came_from = {}                                   # point id -> collection it was found in
    for name in names:
        for query in dict.fromkeys(queries):         # dict.fromkeys drops a repeated question
            points = search(query, pool, collection=name, **only)
            result_lists.append(points)
            for point in points:
                came_from[str(point.id)] = name

    if len(result_lists) == 1:
        points = result_lists[0]
    else:
        points = rrf(result_lists)[:pool]

    hits = []
    for point in points:
        hit = _to_hit(point)
        hit.payload = {**hit.payload, "collection": came_from.get(str(point.id), names[0])}
        hits.append(hit)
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
