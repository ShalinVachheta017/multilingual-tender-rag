"""Retrieval check on a question set: does the right tender / file / page show up in the top results?

    $env:RAGBOT_QDRANT_COLLECTION = "tender_bge-m3_v4"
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


def evidence_match(hit, files, pages, tender_ids=()) -> bool:
    """True when the passage is from a required file and its page range holds the required page."""
    payload = hit.payload or {}
    name = Path(payload.get("rel_path", "")).name
    if tender_ids and payload.get("dtad_id") not in tender_ids:     # many tenders attach a file of the same name
        return False
    start, end = int(payload.get("page_start") or 0), int(payload.get("page_end") or 0)
    for file, page in zip(files, pages):
        if name == file and start <= page <= max(end, start):
            return True
    return False


def first_rank(hits, test) -> int | None:
    """Position (1 = first) of the first hit that passes the test, or None."""
    for position, hit in enumerate(hits, start=1):
        if test(hit):
            return position
    return None


def summarize(rows: list[dict]) -> dict:
    """Recall@k: share of questions with the right thing in the top k. MRR: average of 1 / its position."""
    with_pages = []
    for row in rows:
        if row["has_evidence"]:
            with_pages.append(row)
    out = {"questions": len(rows), "with_page_evidence": len(with_pages)}
    for k in K_LIST:
        out[f"tender_recall@{k}"] = _recall(rows, "tender_rank", k)
        out[f"evidence_recall@{k}"] = _recall(with_pages, "evidence_rank", k)
    out["tender_mrr@10"] = _mrr(rows, "tender_rank")
    out["evidence_mrr@10"] = _mrr(with_pages, "evidence_rank")
    return out


def _recall(rows: list[dict], key: str, k: int) -> float:
    found = 0
    for row in rows:
        if row[key] and row[key] <= k:
            found += 1
    return found / max(len(rows), 1)


def _mrr(rows: list[dict], key: str) -> float:
    scores = []
    for row in rows:
        if row[key]:
            scores.append(1 / row[key])
    return sum(scores) / max(len(rows), 1)       # sum() adds decimals more precisely than a loop with +=


def percentile(values: list[float], q: float) -> float:
    """q = 0.5: the middle value; q = 0.95: only 5% are bigger."""
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(int(q * len(ordered)), len(ordered) - 1)]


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
        if not args.dense:
            return search_hybrid(question, limit=cfg.topk_candidate)[: max(K_LIST)]
        tender = detect_tender_id(question)
        if tender:
            return search_dense(question, limit=max(K_LIST), tender_id=tender)
        return search_dense(question, limit=max(K_LIST))

    dataset = Path(args.dataset)
    questions = []
    for q in json.loads(dataset.read_text(encoding="utf-8"))["questions"]:
        if not q["answerable"] or q.get("dropped"):
            continue
        if args.split != "all" and q.get("split", "dev") != args.split:
            continue
        if args.verified_only and not q.get("verified_by_user"):
            continue
        questions.append(q)
    if questions:
        retrieve(questions[0]["question"])  # warm-up: loading the models must not count as retrieval time

    rows, seconds = [], []
    for q in questions:
        started = time.perf_counter()
        hits = retrieve(q["question"])
        seconds.append(time.perf_counter() - started)
        rows.append(score_one(q, hits))

    summary = {"all": summarize(rows)}
    for lang in sorted({r["language"] for r in rows}):
        summary[lang] = summarize([r for r in rows if r["language"] == lang])
    slices = {}                                   # the same numbers per category, and for scanned / not scanned
    for key in ("category", "ocr"):
        for value in sorted({r[key] for r in rows}, key=str):
            slices[f"{key}={value}"] = summarize([r for r in rows if r[key] == value])
    latency = {"p50_s": round(percentile(seconds, 0.5), 3), "p95_s": round(percentile(seconds, 0.95), 3)}

    mode = "hybrid-only"
    if args.dense:
        mode = "dense-only"
    if pipeline:
        mode = "pipeline"
    settings = {"mode": mode, "collection": CFG.qdrant_collection, "embed_model": CFG.embed_model,
                "pool": cfg.topk_candidate, "rerank": None, "reranker_model": None, "dual_query": None, "translation_model": None}
    if pipeline:
        settings["rerank"] = cfg.use_rerank
        settings["reranker_model"] = cfg.reranker_model
        settings["dual_query"] = cfg.dual_query
        if cfg.dual_query:
            settings["translation_model"] = cfg.llm_model if cfg.use_llm else cfg.translate_model
    settings.update(config_state(cfg))
    settings.update(git_state())

    print(f"collection: {CFG.qdrant_collection} | dataset {dataset.name} | split {args.split} | {len(rows)} answerable questions | {settings['mode']}"
          f" | retrieval p50 {latency['p50_s']}s p95 {latency['p95_s']}s")
    for name, s in {**summary, **slices}.items():
        print(f"  {name:22} n={s['questions']:3} (pages {s['with_page_evidence']:3}) | tender@5 {s['tender_recall@5']:.3f} | "
              f"page@1 {s['evidence_recall@1']:.3f} @5 {s['evidence_recall@5']:.3f} @10 {s['evidence_recall@10']:.3f} | "
              f"page MRR {s['evidence_mrr@10']:.3f}")

    file_name = f"{dataset.stem}_{args.split}_{CFG.qdrant_collection}"
    if args.tag:
        file_name += f"_{args.tag}"
    out = HERE / "results" / f"{file_name}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"settings": settings, "latency": latency, "collection": CFG.qdrant_collection, "dataset": dataset.name,
                               "split": args.split, "summary": summary, "slices": slices, "rows": rows}, indent=2), encoding="utf-8")
    print(f"written: {out}")


def score_one(q: dict, hits) -> dict:
    """At which position did the right tender and the right page come back?"""
    def right_tender(hit):
        return (hit.payload or {}).get("dtad_id") in q["required_tender_ids"]

    def right_page(hit):
        return evidence_match(hit, q["required_files"], q["required_pages"], q.get("required_tender_ids") or ())

    has_pages = bool(q["required_files"])
    evidence_rank = None
    if has_pages:
        evidence_rank = first_rank(hits, right_page)
    return {"id": q["id"], "language": q.get("language", "de"), "category": q["category"], "ocr": bool(q.get("ocr")),
            "has_evidence": has_pages, "tender_rank": first_rank(hits, right_tender), "evidence_rank": evidence_rank}


if __name__ == "__main__":
    sys.exit(main())
