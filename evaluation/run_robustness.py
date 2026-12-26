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
    longer = []                                   # positions of words with 6 letters or more
    for i, word in enumerate(words):
        if len(re.sub(r"\W", "", word)) >= 6 and not any(c.isdigit() for c in word):    # a changed tender number is another question
            longer.append(i)
    for i in rng.sample(longer, min(n, len(longer))):
        word = words[i]
        j = rng.randrange(1, len(word) - 2)
        words[i] = word[:j] + word[j + 1] + word[j] + word[j + 2:]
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
    questions = []
    for q in json.loads(dataset.read_text(encoding="utf-8"))["questions"]:
        if not q["answerable"] or not q["required_files"] or q.get("dropped"):
            continue
        if args.split != "all" and q.get("split", "dev") != args.split:
            continue
        if args.verified_only and not q.get("verified_by_user"):
            continue
        questions.append(q)

    rng = random.Random(args.seed)
    ranks: dict[str, list] = {}               # form of the question -> position of the right page, per question
    for q in questions:
        for name, text in variants(q, rng).items():
            ranks.setdefault(name, []).append(rank_of_page(q, text))

    summary = {}
    for name, found in ranks.items():
        summary[name] = stats(found)
    base = summary["original"]
    print(f"collection: {CFG.qdrant_collection} | {len(questions)} questions with a page | split {args.split}")
    print(f"{'form of the question':28} {'page@5':>8} {'MRR':>7} {'drop vs original (MRR)':>24}")
    for name, s in summary.items():
        print(f"{name:28} {s['page@5']:8.2f} {s['mrr@10']:7.3f} {s['mrr@10'] - base['mrr@10']:+24.3f}")

    ngram = ""
    if CFG.bm25_ngram:
        ngram = f"_ng{CFG.bm25_ngram}"
    out = HERE / "results" / f"robustness_{dataset.stem}_{args.split}_{CFG.qdrant_collection}{ngram}.json"
    out.write_text(json.dumps({"settings": {"collection": CFG.qdrant_collection, "rerank": CFG.use_rerank, "dual_query": CFG.dual_query,
                                            "pool": CFG.topk_candidate, "bm25_ngram": CFG.bm25_ngram, "seed": args.seed, **git_state()},
                               "questions": len(questions), "summary": summary}, indent=2), encoding="utf-8")
    print(f"written: {out}")


def rank_of_page(q: dict, text: str) -> int | None:
    def right_page(hit):
        return evidence_match(hit, q["required_files"], q["required_pages"], q.get("required_tender_ids") or ())

    hits = retrieve_candidates(text[:1000], CFG, limit=10)
    return first_rank(hits, right_page)


def stats(ranks: list) -> dict:
    count = max(len(ranks), 1)
    in_top_5 = 0
    reciprocal = []
    for rank in ranks:
        if rank:
            reciprocal.append(1 / rank)
            if rank <= 5:
                in_top_5 += 1
    return {"page@5": in_top_5 / count, "mrr@10": sum(reciprocal) / count}


if __name__ == "__main__":
    sys.exit(main())
