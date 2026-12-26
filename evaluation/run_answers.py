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
    terms = re.findall(r"\d[\d.,/:-]*\d|\d", text)
    for word in re.findall(r"[^\W\d_]{4,}", text.lower()):
        if word not in STOP:
            terms.append(word)
    return list(dict.fromkeys(terms))               # removes doubles, keeps the order


MONTHS = {}
for number, names in enumerate(["january januar", "february februar", "march märz", "april", "may mai", "june juni", "july juli",
                                "august", "september", "october oktober", "november", "december dezember"], 1):
    for name in names.split():
        MONTHS[name] = number
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))


def normalise(text: str) -> str:
    """One spelling per fact: sources in brackets removed, dates as 03.06.2023, numbers without separators (14,46 = 14.46)."""
    def date(day, month, year):
        return f" {int(day):02d}.{int(month):02d}.{year} "

    def written_day_first(m):                      # "3rd June 2023"
        return date(m[1], MONTHS[m[2]], m[3])

    def written_month_first(m):                    # "June 3, 2023"
        return date(m[2], MONTHS[m[1]], m[3])

    def year_first(m):                             # "2023-06-03"
        return date(m[3], m[2], m[1])

    def day_first(m):                              # "3.6.2023"
        return date(m[1], m[2], m[3])

    def number(m):
        written = m.group()
        if DATE.fullmatch(written):
            return written
        written = re.sub(r"[.,](?=\d{3}(?!\d))", "", written).replace(",", ".")   # 3.000.000,00 and 3,000,000.00 -> 3000000.00
        return re.sub(r"\.0+$", "", written)

    text = re.sub(r"\[[^\]]*\]", " ", text.lower())                          # a page number in a citation is not an answer
    text = re.sub(rf"\b(\d{{1,2}})(?:st|nd|rd|th|\.)?\s+({_MONTH})\s+(\d{{4}})", written_day_first, text)
    text = re.sub(rf"\b({_MONTH})\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})", written_month_first, text)
    text = re.sub(r"\b(\d{4})-(\d{2})-(\d{2})\b", year_first, text)
    text = re.sub(r"\b(\d{1,2})\.(\d{1,2})\.(\d{4})\b", day_first, text)
    return re.sub(r"\d+(?:[.,]\d+)*", number, text)


DATE = re.compile(r"\d{2}\.\d{2}\.\d{4}")
NUMBER = re.compile(r"\d+(?:\.\d+)*")


def _matches_one(expected: str, got: str, share: float) -> bool:
    expected, got = normalise(expected), normalise(got)
    numbers_needed = set(NUMBER.findall(expected))
    if len(numbers_needed) == 1 and DATE.fullmatch(next(iter(numbers_needed))):
        return set(DATE.findall(got)) == numbers_needed     # one date is the whole answer; a second date in the reply is hedging

    words_needed = set()
    for term in key_terms(expected):
        if not term[0].isdigit():
            words_needed.add(term)
    terms = numbers_needed | words_needed
    numbers_given = set(NUMBER.findall(got))
    # every number must be there as a whole number, not inside another one
    if not terms or not numbers_needed <= numbers_given:
        return False

    found = len(numbers_needed)
    for word in words_needed:
        if word in got:
            found += 1
    return found / len(terms) >= share


def answer_matches(expected: str | list[str], got: str, share: float = 0.6) -> bool:
    """`expected` may hold the same answer in both languages (the question pair): a right fact is right in either."""
    if isinstance(expected, str):
        expected = [expected]
    for one in expected:
        if _matches_one(one, got, share):
            return True
    return False


LATER = re.compile(r"später|zuletzt|länger|\blater\b|\blast\b|\blonger\b", re.I)


def names_the_later_one(expected: str, got: str) -> bool:
    """For "which one ends later?": listing both dates is no answer, the right tender must be named as the later one.

    The expected answer starts with that tender's id."""
    winner = re.search(r"\d{8}", expected)[0]
    ids = list(re.finditer(r"(?<!\d)\d{8}(?!\d)", got))
    named = set()
    for match in ids:
        named.add(match[0])
    if named == {winner}:
        return True

    later_word = LATER.search(got)
    if not later_word or not ids:
        return False
    chosen = ids[0][0]                           # "later: <id>" - the first id
    for match in ids:
        if match.start() < later_word.start():
            chosen = match[0]                    # "<id> ends later" - the last id before the word
    return chosen == winner


def citation_correct(text: str, files: list[str], pages: list[int]) -> bool:
    """True when the answer cites a required file with a page range that holds the required page."""
    for name, spans in CITATION.findall(text):
        cited_file = Path(name.strip()).name
        for start, end in PAGES.findall(spans):
            low, high = int(start), int(end or start)
            for file, page in zip(files, pages):
                if cited_file == file and low <= page <= high:
                    return True
    return False


def invented_citation(text: str, hits) -> bool:
    """True when the answer cites a file that was not in the prompt (a small model copies or makes up names)."""
    known = set()
    for hit in hits:
        known.add(PureWindowsPath((hit.payload or {}).get("rel_path") or hit.source or "").name)
    for name, _ in CITATION.findall(text):
        if Path(name.strip()).name not in known:
            return True
    return False


def is_right(q: dict, expected: list[str], got: str) -> bool:
    if len(set(q["required_tender_ids"])) > 1 and re.search(r"später|later", q["question"], re.I):
        if not names_the_later_one(q["expected_answer"], got):
            return False
        winner_date = re.search(r"\d{2}\.\d{2}\.\d{4}", q["expected_answer"])
        return not winner_date or winner_date[0] in normalise(got)
    if answer_matches(expected, got):
        return True
    # `also_accept`: other wordings of the same fact (a translated title, no postcode). Every word and number must be there.
    for other in q.get("also_accept", []):
        if _matches_one(other, got, 1.0):
            return True
    return False


def pair_answers(questions: list[dict]) -> dict[str, list[str]]:
    """Question id -> the expected answers of its German/English pair."""
    pairs: dict[str, list[str]] = {}
    for q in questions:
        pairs.setdefault(q["pair_id"], []).append(q["expected_answer"])
    answers = {}
    for q in questions:
        answers[q["id"]] = pairs[q["pair_id"]]
    return answers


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
    questions = choose_questions(all_questions, args)
    if questions:
        CFG.llm_model = args.model      # translation reads it too: one model per run, never a mix
        warm_up()                       # model loading is not answer time

    rows = []
    for i, q in enumerate(questions, 1):
        row = check_one(q, expected, args.model)
        rows.append(row)
        print(f"[{i}/{len(questions)}] {q['id']:8} {row['failure_stage']:28} {row['seconds']['total']:5.1f}s", flush=True)

    summary = summarise(rows)
    settings = {"model": args.model, "collection": CFG.qdrant_collection, "embed_model": CFG.embed_model,
                "pool": CFG.topk_candidate, "rerank": CFG.use_rerank, "dual_query": CFG.dual_query,
                "min_rerank_score": CFG.min_rerank_score, "max_context_chars": CFG.max_context_chars,
                "llm_num_ctx": CFG.llm_num_ctx, "verified_only": args.verified_only, **config_state(), **git_state()}

    print(json.dumps(summary, indent=2))
    safe_model = re.sub(r"[^\w.-]", "-", args.model)
    name = f"answers_{dataset.stem}_{args.split}_{safe_model}"
    if args.tag:
        name += f"_{args.tag}"
    out = HERE / "results" / f"{name}.json"
    out.write_text(json.dumps({"settings": settings, "dataset": dataset.name, "split": args.split,
                               "summary": summary, "rows": rows}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"written: {out}")


def choose_questions(all_questions: list[dict], args) -> list[dict]:
    """Not dropped, in the wanted split, and checked by hand when that is asked for."""
    chosen = []
    for q in all_questions:
        if q.get("dropped"):
            continue
        if args.split != "all" and q.get("split", "dev") != args.split:
            continue
        if args.verified_only and not q.get("verified_by_user"):
            continue
        chosen.append(q)
    if args.max_questions:
        chosen = chosen[: args.max_questions]
    return chosen


def check_one(q: dict, expected: dict, model: str) -> dict:
    """Ask one question and record everything about the answer."""
    started = time.perf_counter()
    result = answer(q["question"], model=model)
    total = time.perf_counter() - started
    if result.reason == "model_down":   # an outage must not be scored as wrong answers
        sys.exit(f"{q['id']}: the answer model did not answer. Nothing was written.")

    files, pages = q["required_files"], q["required_pages"]
    prompt_hits = []                     # the passages the model was given
    if result.reason not in ("no_hits", "outcome", "low_rerank_score"):
        prompt_hits = context_hits(result.hits, CFG.max_context_chars)

    tender_retrieved = False
    for hit in result.hits:
        if (hit.payload or {}).get("dtad_id") in q["required_tender_ids"]:
            tender_retrieved = True
    evidence_retrieved, evidence_in_prompt = None, None      # None: the question has no page to find
    if files:
        wanted = q.get("required_tender_ids") or ()          # many tenders attach a file of the same name
        evidence_retrieved = _any_evidence(result.hits, files, pages, wanted)
        evidence_in_prompt = _any_evidence(prompt_hits, files, pages, wanted)

    answer_match, right_citation, verified = None, None, None
    if q["answerable"]:
        answer_match = (not result.refused) and is_right(q, expected[q["id"]], result.text)
    if files and not result.refused:
        right_citation = citation_correct(result.text, files, pages)
        wanted = q.get("required_tender_ids")
        if right_citation and wanted:          # the same file name in another tender is another page
            right_citation = any(c.get("tender_id") in wanted for c in result.citations)
    if not result.refused:
        verified = result.verified

    citations = []
    for citation in result.citations:
        citations.append({k: citation[k] for k in ("label", "quote", "quoted_by_model")})
    seconds = {}
    for stage, value in result.timings.items():
        seconds[stage] = round(value, 3)
    seconds["total"] = round(total, 3)
    top_score = None
    if result.hits:
        top_score = result.hits[0].rerank_score

    row = {
        "id": q["id"], "language": q.get("language"), "category": q["category"], "answerable": q["answerable"],
        "has_evidence": bool(files),
        "tender_retrieved": tender_retrieved,
        "evidence_retrieved": evidence_retrieved,
        "evidence_in_prompt": evidence_in_prompt,
        "refused": result.refused, "refusal_reason": result.reason,
        "language_ok": language_of(re.sub(r"\[[^\]]*\]", " ", result.text)) == q.get("language"),   # rough on very short answers
        "answer_match": answer_match,
        "citation_correct": right_citation,
        "verified": verified,
        "citations": citations,
        "invented_citation": invented_citation(result.text, prompt_hits),
        "top_rerank_score": top_score,
        "seconds": seconds,
        "question": q["question"], "expected": q["expected_answer"], "answer": result.text,
    }
    row["failure_stage"] = failure_stage(q, row)
    return row


def _any_evidence(hits, files: list[str], pages: list[int], tender_ids=()) -> bool:
    for hit in hits:
        if evidence_match(hit, files, pages, tender_ids):
            return True
    return False


def share(part: int, whole: int) -> float:
    return part / max(whole, 1)          # 0 of 0 is 0


def summarise(rows: list[dict]) -> dict:
    """The numbers for the whole question set."""
    answerable, unanswerable, cited, refused = [], [], [], []
    for row in rows:
        if row["answerable"]:
            answerable.append(row)
            if row["citation_correct"] is not None:
                cited.append(row)
        else:
            unanswerable.append(row)
        if row["refused"]:
            refused.append(row)

    matched = right_citations = verified = answered = wrong_but_verified = wrongly_refused = 0
    for row in answerable:
        matched += bool(row["answer_match"])
        wrongly_refused += row["refused"]
        wrong_but_verified += bool(row["verified"]) and not row["answer_match"]
        if not row["refused"]:
            answered += 1
            verified += bool(row["verified"])
    for row in cited:
        right_citations += row["citation_correct"]
    rightly_refused = 0
    for row in unanswerable:
        rightly_refused += row["refused"]
    refused_and_unanswerable = 0
    for row in refused:
        refused_and_unanswerable += not row["answerable"]
    invented = 0
    for row in rows:
        invented += row["invented_citation"]

    stages = Counter()
    for row in rows:
        stages[row["failure_stage"]] += 1
    latency = {}
    for stage in ["translate", "search", "rerank", "llm", "total"]:
        values = []
        for row in rows:
            if stage in row["seconds"]:            # a refusal or a code answer skips stages: that is not 0 seconds
                values.append(row["seconds"][stage])
        if not values:
            continue
        latency[stage] = {"p50": round(percentile(values, 0.5), 3), "p95": round(percentile(values, 0.95), 3)}

    return {
        "questions": len(rows), "answerable": len(answerable), "unanswerable": len(unanswerable),
        "answer_match": share(matched, len(answerable)),
        "citation_correct": share(right_citations, len(cited)), "citation_checked": len(cited),
        "verified_share": share(verified, answered),
        "wrong_but_verified": wrong_but_verified,
        "invented_citations": invented,
        "false_refusal_rate": share(wrongly_refused, len(answerable)),
        "abstention_recall": share(rightly_refused, len(unanswerable)),
        "abstention_precision": share(refused_and_unanswerable, len(refused)),
        "failure_stages": dict(stages),
        "latency_s": latency,
    }


if __name__ == "__main__":
    sys.exit(main())
