"""Generate the hard retrieval set: 80 facts x German/English x with/without the tender number = 320 questions.

    python evaluation/generate_hard_questions.py                 # needs data/chunks/*.jsonl and Ollama running
    python evaluation/run_eval.py --dataset evaluation/datasets/hard_320.json --split dev --pipeline

Why it is hard: a local model writes every question in other words than the text, and half of the questions ("open") do not
name the tender, so one page has to be found among all tenders. Only passages that stand in one file are used, so the
expected page is almost always the only right one. Made for comparing search settings (many questions, small differences), NOT for judging
answers: the questions are machine-written and not checked by hand, and the scores are lower bounds.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd
from generate_questions import NUMBER, boilerplate_keys, good_evidence, load_chunks, norm, record

from src.core.config import CFG
from src.core.io import normalize_columns
from src.core.llm import ask_json

OUT = Path(__file__).parent / "datasets" / "hard_320.json"
KEYS = ("frage", "antwort", "question_en", "answer_en")
REPLY = {"type": "object", "properties": {}, "required": list(KEYS)}
for key in KEYS:
    REPLY["properties"][key] = {"type": "string"}
VAGUE = re.compile(r"ausschnitt|abschnitt|dokument|textstelle|\btext\b|excerpt|document|passage|section|diese[rms]? ausschreibung|this tender", re.I)

MAIL = re.compile(r"[\w.+-]+@[\w.-]+")           # the file is public: no addresses of people


def fingerprint(text: str) -> str:
    """The words without numbers: two versions of one document have the same fingerprint."""
    return " ".join(re.findall(r"[^\W\d_]{3,}", text.lower())[:40])


def ask(model: str, chunk: dict, title: str) -> dict | None:
    prompt = (
        f"Ausschnitt aus den Vergabeunterlagen „{title}“:\n{chunk['text']}\n\n"
        "Schreibe EINE Frage nach einer genauen Angabe (Zahl, Maß, Frist, Material, Pflicht) aus dem Ausschnitt. Regeln:\n"
        "- Frage wie jemand, der den Text nicht kennt: benutze Synonyme und Umschreibungen, keine Wortfolge aus dem Text.\n"
        "- Nenne das Vorhaben, den Ort oder das Bauteil, damit die Frage ohne den Ausschnitt verständlich und eindeutig ist.\n"
        "- Sage nicht „Text“, „Ausschnitt“ oder „Dokument“.\n"
        "Antworte als JSON: frage, antwort (kurz, genau), question_en, answer_en (gute englische Übersetzung, auch der Fachwörter)."
    )
    try:
        data = {}
        for key, value in ask_json(prompt, REPLY, model).items():
            data[key] = norm(value)
    except Exception as e:  # noqa: BLE001
        print(f"  model problem: {type(e).__name__}: {e}", file=sys.stderr)
        return None
    if not is_usable(data, norm(chunk["text"]).lower()):
        return None
    return data


def is_usable(data: dict, text: str) -> bool:
    """Checks on what the model wrote: complete, sensible length, own words, no invented numbers."""
    if not all(data.values()):
        return False
    if not 40 < len(data["frage"]) < 260 or len(data["antwort"]) >= 200:
        return False
    words = data["frage"].lower().rstrip("?").split()
    for i in range(len(words) - 4):
        if " ".join(words[i:i + 5]) in text:            # five words in a row copied from the text
            return False
    if VAGUE.search(data["frage"]) or VAGUE.search(data["question_en"]):
        return False
    for number in NUMBER.findall(data["antwort"]):
        if number.strip(".,") not in text:
            return False
    return True


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default=CFG.llm_model)
    p.add_argument("--facts", type=int, default=80)
    p.add_argument("--seed", type=int, default=25)
    p.add_argument("--out", default=str(OUT))
    args = p.parse_args()

    titles = normalize_columns(pd.read_excel(CFG.metadata_path, dtype=str)).set_index("dtad_id")["titel"]
    chunks = load_chunks(CFG.chunks_path)
    files = defaultdict(set)                      # which files hold this text
    for c in chunks:
        files[fingerprint(c["text"])].add(c["rel_path"])
    boiler = boilerplate_keys(chunks)
    pool = []                                     # good passages that stand in one file only
    for c in chunks:
        if c["tender_id"] in titles.index and good_evidence(c, boiler) and len(files[fingerprint(c["text"])]) == 1:
            pool.append(c)
    random.Random(args.seed).shuffle(pool)
    pool_tenders = set()
    for c in pool:
        pool_tenders.add(c["tender_id"])
    print(f"{len(pool)} usable passages in {len(pool_tenders)} tenders", flush=True)

    rows, per_tender, tried = [], defaultdict(int), 0
    for c in pool:
        tid = c["tender_id"]
        if len(rows) >= 4 * args.facts:
            break
        if per_tender[tid] >= 2:
            continue
        tried += 1
        data = ask(args.model, c, titles[tid])
        if not data:
            continue
        per_tender[tid] += 1
        n = len(rows) // 4 + 1
        rows += four_questions(n, c, data)
        if n % 20 == 0:
            print(f"{n} facts from {tried} passages", flush=True)
    Path(args.out).write_text(json.dumps({"name": "hard_320", "seed": args.seed, "model": args.model,
                                          "note": "Machine-written, not checked by hand. For comparing search settings only.",
                                          "questions": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(rows)} questions from {tried} passages and {len(per_tender)} tenders written to {args.out}")


def four_questions(n: int, c: dict, data: dict) -> list[dict]:
    """One fact as 4 questions: without and with the tender number, each in German and English."""
    tid = c["tender_id"]
    evidence = MAIL.sub("[e-mail]", f"{c['file']} S.{c['page']}: {norm(c['text'])[:160]}")
    rows = []
    for kind, de, en in (("open", "", ""), ("named", f" (Ausschreibung {tid})", f" (tender {tid})")):
        rows += record(f"h{n:03d}_{kind}", "dev", kind, [tid], [c["file"]], [c["page"]],
                       (data["frage"].rstrip("? ") + de + "?", data["antwort"]), (data["question_en"].rstrip("? ") + en + "?", data["answer_en"]),
                       ocr=c["ocr"], evidence=evidence)
    return rows


if __name__ == "__main__":
    main()
