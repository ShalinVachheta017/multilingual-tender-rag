"""Retrieval check on a question set: does the right tender / file / page show up in the top results?

    $env:RAGBOT_QDRANT_COLLECTION = "tender_bge-m3_v1"
    python evaluation/run_eval.py --dataset evaluation/datasets/g_de_en_48.json --split dev
    python evaluation/run_eval.py --dataset ... --split dev --rerank off --tag rerank-off   # the real pipeline, one change

Deterministic: no answer LLM involved. Reported separately for German and English, and for all questions together.
Tender-level hit    = a result that comes from a required tender.
Evidence-level hit  = a result from the required file whose page range contains the required page.

Default mode = hybrid search only (BM25 + vectors, RRF over `topk_candidate` candidates): the controlled test
for comparing embedders. Any of --pipeline / --rerank / --dual-query / --pool uses the real pipeline
(`retrieve_candidates`: German translation of the query, reranker, final cut) so each of its parts can be measured.

The result is written to evaluation/results/<dataset>_<split>_<collection>[_<tag>].json, with the settings,
the git commit and the retrieval time (p50 / p95), so every number can be reproduced.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

from src.core.config import CFG
from src.core.retrieval import retrieve_candidates
from src.core.search import detect_tender_id, search_dense, search_hybrid

HERE = Path(__file__).parent
K_LIST = (1, 5, 10)


def evidence_match(hit, files, pages) -> bool:
    payload = hit.payload or {}
    name = Path(payload.get("rel_path", "")).name
    start, end = int(payload.get("page_start") or 0), int(payload.get("page_end") or 0)
    return any(name == f and start <= p <= max(end, start) for f, p in zip(files, pages))


def first_rank(hits, test) -> int | None:
    return next((i for i, h in enumerate(hits, start=1) if test(h)), None)


def summarize(rows: list[dict]) -> dict:
    n_t = len(rows)
    ev = [r for r in rows if r["has_evidence"]]
    out = {"questions": n_t, "with_page_evidence": len(ev)}
    for k in K_LIST:
        out[f"tender_recall@{k}"] = sum(bool(r["tender_rank"]) and r["tender_rank"] <= k for r in rows) / max(n_t, 1)
        out[f"evidence_recall@{k}"] = sum(bool(r["evidence_rank"]) and r["evidence_rank"] <= k for r in ev) / max(len(ev), 1)
    out["tender_mrr@10"] = sum(1 / r["tender_rank"] for r in rows if r["tender_rank"]) / max(n_t, 1)
    out["evidence_mrr@10"] = sum(1 / r["evidence_rank"] for r in ev if r["evidence_rank"]) / max(len(ev), 1)
    return out


def percentile(values: list[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(int(q * len(ordered)), len(ordered) - 1)] if ordered else 0.0


def git_state() -> dict:
    def git(*args):
        return subprocess.run(["git", *args], capture_output=True, text=True, cwd=HERE.parent).stdout.strip()
    return {"commit": git("rev-parse", "--short", "HEAD"), "uncommitted_changes": bool(git("status", "--porcelain", "--untracked-files=no"))}


def config_state(cfg=CFG) -> dict:
    """The settings that change a result, for the result file."""
    keys = ("use_facts", "use_llm", "final_k", "rerank_candidates", "rerank_weight", "embed_query_prefix", "bm25_ngram")
    return {k: getattr(cfg, k) for k in keys}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", default=str(HERE / "datasets" / "mini_questions.json"))
    p.add_argument("--split", default="all", choices=["all", "dev", "test"])
    p.add_argument("--verified-only", action="store_true", help="use only questions you confirmed with verify_questions.py (dropped ones are always left out)")
    p.add_argument("--pipeline", action="store_true", help="use the real pipeline (retrieve_candidates) instead of hybrid search only")
    p.add_argument("--dense", action="store_true", help="vector search only, without keywords: the embedding model on its own")
    p.add_argument("--rerank", choices=["on", "off"], help="reranker on or off (implies --pipeline)")
    p.add_argument("--dual-query", dest="dual_query", choices=["on", "off"], help="also search with a German translation of the query (implies --pipeline)")
    p.add_argument("--pool", type=int, help="candidates searched before reranking, instead of topk_candidate (implies --pipeline)")
    p.add_argument("--tag", default="", help="added to the result file name, e.g. rerank-off")
    args = p.parse_args()

    changes = {}
    if args.rerank:
        changes["use_rerank"] = args.rerank == "on"
    if args.dual_query:
        changes["dual_query"] = args.dual_query == "on"
    if args.pool:
        changes["topk_candidate"] = args.pool
    cfg = CFG.model_copy(update=changes)
    pipeline = args.pipeline or bool(changes)

    def retrieve(question: str):
        if pipeline:
            return retrieve_candidates(question, cfg, limit=max(K_LIST))
        if args.dense:
            tender = detect_tender_id(question)
            return search_dense(question, limit=max(K_LIST), **({"tender_id": tender} if tender else {}))
        return search_hybrid(question, limit=cfg.topk_candidate)[: max(K_LIST)]

    dataset = Path(args.dataset)
    questions = json.loads(dataset.read_text(encoding="utf-8"))["questions"]
    questions = [q for q in questions
                 if q["answerable"] and not q.get("dropped")
                 and (args.split == "all" or q.get("split", "dev") == args.split)
                 and (not args.verified_only or q.get("verified_by_user"))]
    if questions:
        retrieve(questions[0]["question"])  # warm-up: loading the models must not count as retrieval time
    rows, seconds = [], []
    for q in questions:
        t0 = time.perf_counter()
        hits = retrieve(q["question"])
        seconds.append(time.perf_counter() - t0)
        has_ev = bool(q["required_files"])
        rows.append({
            "id": q["id"], "language": q.get("language", "de"), "category": q["category"], "ocr": bool(q.get("ocr")),
            "has_evidence": has_ev,
            "tender_rank": first_rank(hits, lambda h: (h.payload or {}).get("dtad_id") in q["required_tender_ids"]),
            "evidence_rank": first_rank(hits, lambda h: evidence_match(h, q["required_files"], q["required_pages"])) if has_ev else None,
        })

    summary = {"all": summarize(rows)}
    for lang in sorted({r["language"] for r in rows}):
        summary[lang] = summarize([r for r in rows if r["language"] == lang])
    slices = {f"{key}={value}": summarize([r for r in rows if r[key] == value])
              for key in ("category", "ocr") for value in sorted({r[key] for r in rows}, key=str)}
    latency = {"p50_s": round(percentile(seconds, 0.5), 3), "p95_s": round(percentile(seconds, 0.95), 3)}
    settings = {"mode": "pipeline" if pipeline else "dense-only" if args.dense else "hybrid-only", "collection": CFG.qdrant_collection, "embed_model": CFG.embed_model,
                "pool": cfg.topk_candidate, "rerank": cfg.use_rerank if pipeline else None, "reranker_model": cfg.reranker_model if pipeline else None,
                "dual_query": cfg.dual_query if pipeline else None, "translation_model": (cfg.llm_model if cfg.use_llm else cfg.translate_model) if pipeline and cfg.dual_query else None,
                **config_state(cfg), **git_state()}

    print(f"collection: {CFG.qdrant_collection} | dataset {dataset.name} | split {args.split} | {len(rows)} answerable questions | {settings['mode']}"
          f" | retrieval p50 {latency['p50_s']}s p95 {latency['p95_s']}s")
    for name, s in {**summary, **slices}.items():
        print(f"  {name:22} n={s['questions']:3} (pages {s['with_page_evidence']:3}) | tender@5 {s['tender_recall@5']:.3f} | "
              f"page@1 {s['evidence_recall@1']:.3f} @5 {s['evidence_recall@5']:.3f} @10 {s['evidence_recall@10']:.3f} | "
              f"page MRR {s['evidence_mrr@10']:.3f}")

    out = HERE / "results" / f"{dataset.stem}_{args.split}_{CFG.qdrant_collection}{'_' + args.tag if args.tag else ''}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"settings": settings, "latency": latency, "collection": CFG.qdrant_collection, "dataset": dataset.name,
                               "split": args.split, "summary": summary, "slices": slices, "rows": rows}, indent=2), encoding="utf-8")
    print(f"written: {out}")


if __name__ == "__main__":
    sys.exit(main())
