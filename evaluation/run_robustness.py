"""Robustness check: does retrieval still find the right page when the question is written differently?

    python evaluation/run_robustness.py --dataset evaluation/datasets/g_de_en_48.json --split dev

Each answerable question with a page is asked in several forms (no LLM involved, the real retrieval pipeline):
    original, lowercase and no punctuation, umlauts spelled out (ä -> ae), two typos, a polite filler phrase,
    UPPERCASE, and a very long question (the question repeated with filler). The report shows page recall@5 and MRR
for each form and the drop against the original: a large drop is a weakness to fix (query normalisation, fuzzy keywords).
Written to evaluation/results/robustness_<dataset>_<split>_<collection>.json with the settings and the git commit.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

from run_eval import evidence_match, first_rank, git_state

from src.core.config import CFG
from src.core.retrieval import retrieve_candidates

HERE = Path(__file__).parent
ASCII = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue"})


def typos(text: str, rng: random.Random, n: int = 2) -> str:
    """Swap two neighbouring letters inside n of the longer words."""
    words = text.split()
    longer = [i for i, w in enumerate(words) if len(re.sub(r"\W", "", w)) >= 6]
    for i in rng.sample(longer, min(n, len(longer))):
        w = words[i]
        j = rng.randrange(1, len(w) - 2)
        words[i] = w[:j] + w[j + 1] + w[j] + w[j + 2:]
    return " ".join(words)


def variants(q: dict, rng: random.Random) -> dict[str, str]:
    text, de = q["question"], q.get("language", "de") == "de"
    filler = "Hallo, kannst du mir bitte kurz sagen: " if de else "Hi, could you please tell me briefly: "
    return {
        "original": text,
        "lowercase, no punctuation": re.sub(r"[^\w\s]", "", text.lower()),
        "umlauts spelled out": text.translate(ASCII),
        "two typos": typos(text, rng),
        "polite filler": filler + text,
        "UPPERCASE": text.upper(),
        "very long": " ".join([text] + [filler + text] * 3),
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", default=str(HERE / "datasets" / "g_de_en_48.json"))
    p.add_argument("--split", default="dev", choices=["all", "dev", "test"])
    p.add_argument("--verified-only", action="store_true")
    p.add_argument("--seed", type=int, default=7)
    args = p.parse_args()

    dataset = Path(args.dataset)
    questions = [q for q in json.loads(dataset.read_text(encoding="utf-8"))["questions"]
                 if q["answerable"] and q["required_files"] and not q.get("dropped")
                 and (args.split == "all" or q.get("split", "dev") == args.split)
                 and (not args.verified_only or q.get("verified_by_user"))]
    rng = random.Random(args.seed)
    ranks: dict[str, list] = {}
    for q in questions:
        for name, text in variants(q, rng).items():
            hits = retrieve_candidates(text[:1000], CFG, limit=10)
            ranks.setdefault(name, []).append(first_rank(hits, lambda h: evidence_match(h, q["required_files"], q["required_pages"])))

    def stats(r):
        n = max(len(r), 1)
        return {"page@5": sum(bool(x) and x <= 5 for x in r) / n, "mrr@10": sum(1 / x for x in r if x) / n}

    summary = {name: stats(r) for name, r in ranks.items()}
    base = summary["original"]
    print(f"collection: {CFG.qdrant_collection} | {len(questions)} questions with a page | split {args.split}")
    print(f"{'form of the question':28} {'page@5':>8} {'MRR':>7} {'drop vs original (MRR)':>24}")
    for name, s in summary.items():
        print(f"{name:28} {s['page@5']:8.2f} {s['mrr@10']:7.3f} {s['mrr@10'] - base['mrr@10']:+24.3f}")
    ng = f"_ng{CFG.bm25_ngram}" if CFG.bm25_ngram else ""
    out = HERE / "results" / f"robustness_{dataset.stem}_{args.split}_{CFG.qdrant_collection}{ng}.json"
    out.write_text(json.dumps({"settings": {"collection": CFG.qdrant_collection, "rerank": CFG.use_rerank, "dual_query": CFG.dual_query,
                                            "pool": CFG.topk_candidate, "bm25_ngram": CFG.bm25_ngram, "seed": args.seed, **git_state()},
                               "questions": len(questions), "summary": summary}, indent=2), encoding="utf-8")
    print(f"written: {out}")


if __name__ == "__main__":
    sys.exit(main())
