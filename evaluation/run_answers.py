"""Answer check: run the full pipeline (the same `answer()` the API and the UI use) on a question set.

    python evaluation/run_answers.py --dataset evaluation/datasets/g_de_en_48.json --split dev
    $env:RAGBOT_LLM_MODEL = "gemma3:4b"; python evaluation/run_answers.py ... --tag gemma3

For every question it records the answer, and for the whole set it reports:
- answer match     the expected answer's key terms (dates, numbers, names) appear in the answer, in German or in English;
                   if the expected answer is one date, exactly that date decides (approximate; read the rows)
- citation correct the answer cites the required file with a page range that contains the required page
- abstention       unanswerable questions: refused?  answerable questions: refused by mistake (false refusal)?
- failure stage    for each miss, the first stage that failed: tender not retrieved, page not retrieved,
                   page retrieved but not in the prompt, false refusal, or the answer itself
- latency          p50 / p95 per stage (translate, search, rerank, llm) and in total
Written to evaluation/results/answers_<dataset>_<split>_<model>[_<tag>].json with the settings and the git commit.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path, PureWindowsPath

from run_eval import config_state, evidence_match, git_state, percentile

from src.core.config import CFG
from src.core.citations import context_hits
from src.core.qa import answer, warm_up
from src.core.retrieval import language_of

HERE = Path(__file__).parent
CITATION = re.compile(r"\[([^\[\]:]+?):(p[^\[\]]+)\]")     # [file.pdf:p3], [file.pdf:p3-4], [file.pdf:p19, p20; p79-80]
PAGES = re.compile(r"p(\d+)(?:-(\d+))?")
STOP = {"der", "die", "das", "und", "the", "and", "for", "ist", "sind", "von", "mit", "nicht", "eine", "einer", "den", "dem", "des"}


def key_terms(text: str) -> list[str]:
    """Dates, numbers and longer words: what must be in a correct answer."""
    terms = re.findall(r"\d[\d.,/:-]*\d|\d", text) + [w for w in re.findall(r"[^\W\d_]{4,}", text.lower()) if w not in STOP]
    return list(dict.fromkeys(terms))


MONTHS = {m: i for i, names in enumerate(
    ["january januar", "february februar", "march märz", "april", "may mai", "june juni", "july juli", "august",
     "september", "october oktober", "november", "december dezember"], 1) for m in names.split()}
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))


def normalise(text: str) -> str:
    """One spelling per fact: sources in brackets removed, dates as 03.06.2023, numbers without separators (14,46 = 14.46)."""
    def date(d, m, y):
        return f" {int(d):02d}.{int(m):02d}.{y} "

    def number(m):
        s = m.group()
        if DATE.fullmatch(s):
            return s
        s = re.sub(r"[.,](?=\d{3}(?!\d))", "", s).replace(",", ".")      # 3.000.000,00 and 3,000,000.00 -> 3000000.00
        return re.sub(r"\.0+$", "", s)

    t = re.sub(r"\[[^\]]*\]", " ", text.lower())                          # a page number in a citation is not an answer
    t = re.sub(rf"\b(\d{{1,2}})(?:st|nd|rd|th|\.)?\s+({_MONTH})\s+(\d{{4}})", lambda m: date(m[1], MONTHS[m[2]], m[3]), t)
    t = re.sub(rf"\b({_MONTH})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})", lambda m: date(m[2], MONTHS[m[1]], m[3]), t)
    t = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", lambda m: date(m[3], m[2], m[1]), t)
    t = re.sub(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", lambda m: date(m[1], m[2], m[3]), t)
    return re.sub(r"\d+(?:[.,]\d+)*", number, t)


DATE = re.compile(r"\d{2}\.\d{2}\.\d{4}")
NUMBER = re.compile(r"\d+(?:\.\d+)*")


def _matches_one(expected: str, got: str, share: float) -> bool:
    expected, got = normalise(expected), normalise(got)
    need = set(NUMBER.findall(expected))
    if len(need) == 1 and DATE.fullmatch(next(iter(need))):
        return set(DATE.findall(got)) == need      # one date is the whole answer; a second date in the reply is hedging
    words = {w for w in key_terms(expected) if not w[0].isdigit()}
    terms = need | words
    have = set(NUMBER.findall(got))
    if not terms or not need <= have:              # every number must be there as a whole number, not inside another one
        return False
    return (len(need) + sum(w in got for w in words)) / len(terms) >= share


def answer_matches(expected: str | list[str], got: str, share: float = 0.6) -> bool:
    """`expected` may hold the same answer in both languages (the question pair): a right fact is right in either."""
    return any(_matches_one(e, got, share) for e in ([expected] if isinstance(expected, str) else expected))


LATER = re.compile(r"später|zuletzt|länger|\blater\b|\blast\b|\blonger\b", re.I)


def names_the_later_one(expected: str, got: str) -> bool:
    """For "which one ends later?": listing both dates is no answer, the right tender must be named as the later one.

    The expected answer starts with that tender's id."""
    winner, ids = re.search(r"\d{8}", expected)[0], list(re.finditer(r"(?<!\d)\d{8}(?!\d)", got))
    if {m[0] for m in ids} == {winner}:
        return True
    word = LATER.search(got)
    if not word or not ids:
        return False
    before = [m[0] for m in ids if m.start() < word.start()]
    return (before[-1] if before else ids[0][0]) == winner


def citation_correct(text: str, files: list[str], pages: list[int]) -> bool:
    for name, spans in CITATION.findall(text):
        for start, end in PAGES.findall(spans):
            lo, hi = int(start), int(end or start)
            if any(Path(name.strip()).name == f and lo <= p <= hi for f, p in zip(files, pages)):
                return True
    return False


def invented_citation(text: str, hits) -> bool:
    """True when the answer cites a file that was not in the prompt (a small model copies or makes up names)."""
    known = {PureWindowsPath((h.payload or {}).get("rel_path") or h.source or "").name for h in hits}
    return any(Path(name.strip()).name not in known for name, _ in CITATION.findall(text))


def is_right(q: dict, expected: list[str], got: str) -> bool:
    if len(set(q["required_tender_ids"])) > 1 and re.search(r"später|later", q["question"], re.I):
        winner_date = re.search(r"\d{2}\.\d{2}\.\d{4}", q["expected_answer"])
        return names_the_later_one(q["expected_answer"], got) and (not winner_date or winner_date[0] in normalise(got))
    # `also_accept`: other wordings of the same fact (a translated title, no postcode). Every word and number must be there.
    return answer_matches(expected, got) or any(_matches_one(e, got, 1.0) for e in q.get("also_accept", []))


def pair_answers(questions: list[dict]) -> dict[str, list[str]]:
    """Question id -> the expected answers of its German/English pair."""
    pairs: dict[str, list[str]] = {}
    for q in questions:
        pairs.setdefault(q["pair_id"], []).append(q["expected_answer"])
    return {q["id"]: pairs[q["pair_id"]] for q in questions}


def failure_stage(q: dict, row: dict) -> str:
    if not q["answerable"]:
        return "ok" if row["refused"] else "answered_unanswerable"
    if row["answer_match"]:          # right without the expected page: the same line often stands on another page too
        return "ok"
    if not row["tender_retrieved"]:
        return "tender_not_retrieved"
    if row["has_evidence"] and not row["evidence_retrieved"]:
        return "page_not_retrieved"
    if row["has_evidence"] and not row["evidence_in_prompt"]:
        return "page_not_in_prompt"
    if row["refused"]:
        return "false_refusal"
    return "answer_wrong_or_unsupported"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", default=str(HERE / "datasets" / "g_de_en_48.json"))
    p.add_argument("--split", default="dev", choices=["all", "dev", "test"])
    p.add_argument("--verified-only", action="store_true")
    p.add_argument("--model", default=CFG.llm_model)
    p.add_argument("--max-questions", type=int, default=0, help="stop after this many (0 = all)")
    p.add_argument("--tag", default="")
    args = p.parse_args()

    dataset = Path(args.dataset)
    all_questions = json.loads(dataset.read_text(encoding="utf-8"))["questions"]
    expected = pair_answers(all_questions)
    questions = [q for q in all_questions
                 if not q.get("dropped") and (args.split == "all" or q.get("split", "dev") == args.split)
                 and (not args.verified_only or q.get("verified_by_user"))]
    if args.max_questions:
        questions = questions[: args.max_questions]
    if questions:
        warm_up(CFG.model_copy(update={"llm_model": args.model}))  # model loading is not answer time

    rows = []
    for i, q in enumerate(questions, 1):
        t0 = time.perf_counter()
        res = answer(q["question"], model=args.model)
        total = time.perf_counter() - t0
        if res.reason == "model_down":   # an outage must not be scored as wrong answers
            sys.exit(f"{q['id']}: the answer model did not answer. Nothing was written.")
        files, pages = q["required_files"], q["required_pages"]
        prompt_hits = [] if res.reason in ("no_hits", "outcome", "low_rerank_score") else context_hits(res.hits, CFG.max_context_chars)
        row = {
            "id": q["id"], "language": q.get("language"), "category": q["category"], "answerable": q["answerable"],
            "has_evidence": bool(files),
            "tender_retrieved": any((h.payload or {}).get("dtad_id") in q["required_tender_ids"] for h in res.hits),
            "evidence_retrieved": any(evidence_match(h, files, pages) for h in res.hits) if files else None,
            "evidence_in_prompt": any(evidence_match(h, files, pages) for h in prompt_hits) if files else None,
            "refused": res.refused, "refusal_reason": res.reason,
            "language_ok": language_of(re.sub(r"\[[^\]]*\]", " ", res.text)) == q.get("language"),   # rough on very short answers
            "answer_match": (not res.refused) and is_right(q, expected[q["id"]], res.text) if q["answerable"] else None,
            "citation_correct": citation_correct(res.text, files, pages) if files and not res.refused else None,
            "verified": res.verified if not res.refused else None,
            "citations": [{k: c[k] for k in ("label", "quote", "quoted_by_model")} for c in res.citations],
            "invented_citation": invented_citation(res.text, prompt_hits),
            "top_rerank_score": res.hits[0].rerank_score if res.hits else None,
            "seconds": {**{k: round(v, 3) for k, v in res.timings.items()}, "total": round(total, 3)},
            "question": q["question"], "expected": q["expected_answer"], "answer": res.text,
        }
        row["failure_stage"] = failure_stage(q, row)
        rows.append(row)
        print(f"[{i}/{len(questions)}] {q['id']:8} {row['failure_stage']:28} {total:5.1f}s", flush=True)

    ans = [r for r in rows if r["answerable"]]
    unans = [r for r in rows if not r["answerable"]]
    cited = [r for r in ans if r["citation_correct"] is not None]
    refused = [r for r in rows if r["refused"]]
    stages = ["translate", "search", "rerank", "llm", "total"]
    summary = {
        "questions": len(rows), "answerable": len(ans), "unanswerable": len(unans),
        "answer_match": sum(bool(r["answer_match"]) for r in ans) / max(len(ans), 1),
        "citation_correct": sum(r["citation_correct"] for r in cited) / max(len(cited), 1), "citation_checked": len(cited),
        "verified_share": sum(bool(r["verified"]) for r in ans if not r["refused"]) / max(sum(not r["refused"] for r in ans), 1),
        "wrong_but_verified": sum(bool(r["verified"]) and not r["answer_match"] for r in ans),
        "invented_citations": sum(r["invented_citation"] for r in rows),
        "false_refusal_rate": sum(r["refused"] for r in ans) / max(len(ans), 1),
        "abstention_recall": sum(r["refused"] for r in unans) / max(len(unans), 1),
        "abstention_precision": sum(not r["answerable"] for r in refused) / max(len(refused), 1),
        "failure_stages": dict(Counter(r["failure_stage"] for r in rows)),
        "latency_s": {s: {"p50": round(percentile([r["seconds"].get(s, 0.0) for r in rows], 0.5), 3),
                          "p95": round(percentile([r["seconds"].get(s, 0.0) for r in rows], 0.95), 3)} for s in stages},
    }
    settings = {"model": args.model, "collection": CFG.qdrant_collection, "embed_model": CFG.embed_model,
                "pool": CFG.topk_candidate, "rerank": CFG.use_rerank, "dual_query": CFG.dual_query,
                "min_rerank_score": CFG.min_rerank_score, "max_context_chars": CFG.max_context_chars,
                "llm_num_ctx": CFG.llm_num_ctx, "verified_only": args.verified_only, **config_state(), **git_state()}

    print(json.dumps(summary, indent=2))
    safe_model = re.sub(r"[^\w.-]", "-", args.model)
    out = HERE / "results" / f"answers_{dataset.stem}_{args.split}_{safe_model}{'_' + args.tag if args.tag else ''}.json"
    out.write_text(json.dumps({"settings": settings, "dataset": dataset.name, "split": args.split,
                               "summary": summary, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"written: {out}")


if __name__ == "__main__":
    sys.exit(main())
