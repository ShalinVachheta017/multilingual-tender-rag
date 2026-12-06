"""Question answering: retrieve chunks, optionally rerank them, then ask the local LLM.

    result = answer(question)                     # the one pipeline used by the API, the UI and the evaluation
    hits = retrieve_candidates(question)          # search (+ translate, + rerank)
    text = answer_from_hits(question, hits)       # build the prompt and call Ollama
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from langdetect import detect

from .config import CFG
from .search import detect_tender_id, rrf, search_dense, search_hybrid

logger = logging.getLogger(__name__)

REFUSAL = {"de": "Nicht in den Unterlagen gefunden.", "en": "Not found in the documents."}
_REFUSAL_MARKERS = [s.lower().rstrip(".") for s in REFUSAL.values()] + ["not in the tender data", "weiß es nicht", "don't know", "do not know"]


@dataclass
class Hit:
    text: str
    score: float
    payload: Dict[str, Any]
    page: Optional[int] = None
    source: str = ""
    rerank_score: Optional[float] = None  # 0..1 from the reranker; None when it did not run


@dataclass
class Answer:
    text: str
    hits: List[Hit]
    refused: bool
    reason: str = ""                                          # why it refused: "no_hits", "low_rerank_score" or "model"
    timings: Dict[str, float] = field(default_factory=dict)   # seconds per stage


def _to_hit(point) -> Hit:
    payload = point.payload or {}
    return Hit(
        text=(payload.get("text") or payload.get("chunk_text") or "")[:2000],
        score=float(point.score or 0.0),
        payload=payload,
        page=payload.get("page_start") or payload.get("page"),
        source=payload.get("source_path") or payload.get("source") or "",
    )


def language_of(text: str) -> str:
    try:
        return "de" if detect(text) == "de" else "en"
    except Exception:
        return "de"


def is_refusal(text: str) -> bool:
    low = text.lower()
    return any(m in low for m in _REFUSAL_MARKERS)


# ---------------------------------------------------------------------------
# Retrieval
# ---------------------------------------------------------------------------

def _translate_to_de(text: str) -> str:
    """Translate to German with the local LLM; return the input unchanged if that fails."""
    try:
        import ollama
        prompt = ("Übersetze exakt ins Deutsche. Erhalte Namen, Zahlen, Fachbegriffe. "
                  "Nicht zusammenfassen oder umformulieren.\n\nTEXT:\n" + text + "\n\nDEUTSCH:")
        out = ollama.chat(model=CFG.llm_model, messages=[{"role": "user", "content": prompt}])
        return out["message"]["content"].strip()
    except Exception as e:
        logger.warning("Translation to German failed, using the original question: %s", e)
        return text


@lru_cache(maxsize=1)
def _reranker():
    from FlagEmbedding import FlagReranker
    return FlagReranker(CFG.reranker_model, use_fp16=True)


def _rerank(question: str, hits: List[Hit], cfg) -> List[Hit]:
    """Blend reranker score and search score, keep the best `rerank_keep`. On failure keep the search order."""
    hits = hits[: int(cfg.rerank_candidates)]   # the cross-encoder is the slow step: score only the best of the pool
    try:
        pairs = [(question, h.text[:1800]) for h in hits]
        scores = _reranker().compute_score(pairs, normalize=True, batch_size=int(cfg.rerank_batch), max_length=512)
    except Exception as e:
        logger.warning("Reranker unavailable, keeping search order: %s", e)
        return hits
    for h, s in zip(hits, scores):
        h.rerank_score = float(s)
    w = float(cfg.rerank_weight)
    blended = sorted(hits, key=lambda h: w * h.rerank_score + (1.0 - w) * h.score, reverse=True)
    return blended[: int(cfg.rerank_keep)]


def retrieve_candidates(user_text: str, cfg=CFG, limit: Optional[int] = None,
                        timings: Optional[Dict[str, float]] = None) -> List[Hit]:
    """Search deep (`topk_candidate` candidates), optionally also with a German translation, rerank, then cut to `limit` (default `final_k`).

    Pass a dict as `timings` to get the seconds spent in each stage.
    """
    t = timings if timings is not None else {}
    limit = int(limit or cfg.final_k)          # how many hits the caller gets back
    pool = max(int(cfg.topk_candidate), limit)  # how many candidates are searched and reranked
    search = search_hybrid if cfg.use_hybrid else search_dense

    t0 = time.perf_counter()
    queries = [user_text]
    if cfg.force_german_retrieval or cfg.dual_query:
        german = user_text if language_of(user_text) == "de" else _translate_to_de(user_text)
        queries = [user_text, german] if cfg.dual_query else [german]
    t["translate"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    result_sets = [search(q, pool) for q in dict.fromkeys(queries)]  # drops a duplicate query
    points = result_sets[0] if len(result_sets) == 1 else rrf(result_sets)[:pool]
    hits = [_to_hit(p) for p in points]
    t["search"] = time.perf_counter() - t0

    t0 = time.perf_counter()
    is_id_lookup = bool(re.fullmatch(r"\d{8}", user_text.strip()))  # an exact id needs no reranking
    if cfg.use_rerank and hits and not is_id_lookup:
        hits = _rerank(user_text, hits, cfg)
    t["rerank"] = time.perf_counter() - t0
    return hits[:limit]


# ---------------------------------------------------------------------------
# Answering
# ---------------------------------------------------------------------------

def cite(hit: Hit) -> str:
    name = Path(hit.source).name or "source"
    start, end = hit.payload.get("page_start"), hit.payload.get("page_end")
    if start is None:
        return f"[{name}]"
    return f"[{name}:p{start}]" if end in (None, start) else f"[{name}:p{start}-{end}]"


def context_hits(hits: List[Hit], max_chars: int) -> List[Hit]:
    """The hits that fit in the prompt: whole chunks, best first, until the budget is used (never cut in half)."""
    kept, used = [], 0
    for h in hits:
        size = len(cite(h)) + len(h.text.strip()) + 1
        if not h.text.strip():
            continue
        if kept and used + size > max_chars:
            break
        kept.append(h)
        used += size
    return kept


META_FIELDS = [("titel", "Titel"), ("vergabestelle_komplett", "Vergabestelle"), ("region", "Ort"),
               ("verfahrensart", "Verfahrensart"), ("auftragsart", "Auftragsart"), ("datum", "Datum")]


def _metadata_cards(hits: List[Hit]) -> List[str]:
    """One line of tender facts (title, contracting authority, place, procedure) per tender in the context.

    These facts live in the metadata table, not in the PDF text, so without them "who issues tender X?" cannot be answered.
    """
    cards = {}
    for h in hits:
        tid = h.payload.get("dtad_id")
        if tid and tid not in cards:
            facts = " | ".join(f"{label}: {str(h.payload[k]).strip()}" for k, label in META_FIELDS if h.payload.get(k))
            if facts:
                cards[tid] = f"[Metadaten {tid}]\n{facts}"
    return list(cards.values())


def _build_context(hits: List[Hit], max_chars: int) -> str:
    kept = context_hits(hits, max_chars)
    blocks = _metadata_cards(kept) + [f"{cite(h)}\n{h.text.strip()}" for h in kept]
    return "\n\n---\n\n".join(blocks) or "(no context)"


def build_prompt(question: str, hits: List[Hit], cfg=CFG) -> str:
    refusal = REFUSAL[language_of(question)]
    return (
        "Beantworte die Frage NUR mit dem bereitgestellten Kontext. "
        f"Wenn die Antwort nicht im Kontext steht, antworte genau: \"{refusal}\" "
        "Antworte auf Deutsch, wenn die Frage Deutsch ist; sonst in der Sprache der Frage. "
        "Sei kurz und präzise und nenne die Quelle genau so, wie sie im Kontext in eckigen Klammern steht, z. B. [datei.pdf:p3].\n\n"
        f"Kontext:\n{_build_context(hits, cfg.max_context_chars)}\n\nFrage: {question}\nAntwort:"
    )


def answer_from_hits(question: str, hits: List[Hit], cfg=CFG, model: Optional[str] = None) -> str:
    """Ask the LLM to answer from the given hits only."""
    return _ask_llm(build_prompt(question, hits, cfg), model or cfg.llm_model, cfg)


def answer(question: str, cfg=CFG, limit: Optional[int] = None, model: Optional[str] = None) -> Answer:
    """The whole pipeline: retrieve, decide whether the evidence is good enough, then answer with a citation or refuse."""
    timings: Dict[str, float] = {}
    hits = retrieve_candidates(question, cfg, limit=limit, timings=timings)
    refusal = REFUSAL[language_of(question)]
    if not hits:
        return Answer(refusal, hits, True, "no_hits", timings)
    top = hits[0].rerank_score
    # A question naming a tender gets that tender's facts card, which the reranker cannot see (it scores page text),
    # so the cut-off only applies to open questions; the model itself must still refuse when the answer is missing.
    names_tender = detect_tender_id(question) is not None and hits[0].payload.get("dtad_id") == detect_tender_id(question)
    # ponytail: one global cut-off; calibrate it on the dev split (unanswerable vs answerable questions)
    if top is not None and top < cfg.min_rerank_score and not names_tender:
        return Answer(refusal, hits, True, "low_rerank_score", timings)
    t0 = time.perf_counter()
    text = answer_from_hits(question, hits, cfg, model)
    timings["llm"] = time.perf_counter() - t0
    refused = is_refusal(text)
    return Answer(text, hits, refused, "model" if refused else "", timings)


def answer_query(user_text: str, cfg=CFG) -> str:
    """Retrieve and answer in one call (text only)."""
    return answer(user_text, cfg).text


def _ask_llm(prompt: str, model: str, cfg=CFG) -> str:
    """Call Ollama with the Python client; if that fails, try its HTTP API."""
    options = {"num_predict": 256, "temperature": 0.2, "top_p": 0.9, "num_ctx": int(cfg.llm_num_ctx)}
    try:
        import ollama
        reply = ollama.chat(model=model, messages=[{"role": "user", "content": prompt}], options=options)
        return reply["message"]["content"].strip()
    except Exception as client_error:
        try:
            r = requests.post("http://localhost:11434/api/generate", timeout=120,
                              json={"model": model, "prompt": prompt, "options": options, "stream": False})
            r.raise_for_status()
            return (r.json().get("response") or "").strip() or "[LLM returned empty response]"
        except Exception as http_error:
            return (f"[LLM unavailable - Ollama: {client_error}, API: {http_error}] "
                    "Based on the context, I found relevant documents but cannot generate an answer.")
