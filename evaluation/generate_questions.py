"""Generate the evaluation set: 24 base questions, each in German and in English = 48 questions.

    python evaluation/generate_questions.py                      # needs data/chunks/*.jsonl and Ollama running
    python evaluation/generate_questions.py --model gemma3:4b --seed 7

Two sources, so the answers can be trusted:
  * Templates, filled from the tender Excel and from exact patterns in the text ("Bindefrist endet am ...").
    The answer is read from the data, not written by a model.
  * A local LLM (default gemma3:4b, on the GPU) that writes a question and answer from one distinctive chunk.
    An answer is only kept if every number in it appears in that chunk, and the question must name the tender id.
Tenders are split first: 2/3 go to "dev" and 1/3 to "test", so no tender contributes to both splits.
Boilerplate (the same opening text in 3 or more tenders) and badly OCR'd chunks are never used as evidence.
Every record starts with verified_by_user = false: check them with evaluation/verify_questions.py.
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

from src.core.config import CFG
from src.core.io import normalize_columns
from src.core.prepare import read_records

OUT = Path(__file__).parent / "datasets" / "g_de_en_48.json"
# base questions per split: dev 16 + test 8 = 24, each asked in two languages = 48 questions
QUOTAS = {
    "dev":  {"metadata": 3, "exact_id": 1, "single_fact": 3, "llm_fact": 4, "scanned_page": 2, "multi_document": 1, "unanswerable": 2},
    "test": {"metadata": 1, "exact_id": 1, "single_fact": 1, "llm_fact": 2, "scanned_page": 1, "multi_document": 1, "unanswerable": 1},
}
BINDEFRIST = re.compile(r"Bindefrist\s+endet\s+am\s+(\d{2}\.\d{2}\.\d{4})")
DATE = re.compile(r"\b\d{2}\.\d{2}\.\d{4}\b")
NUMBER = re.compile(r"\d[\d.,]*")
FACT_WORDS = re.compile(r"Euro|€|Prozent|%|m²|m³|Stück|Monate|Wochen|Kalendertage|Werktage|Meter| mm\b| cm\b", re.I)


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def alpha_ratio(text: str) -> float:
    """Share of letters and spaces; low for badly OCR'd text."""
    good = 0
    for character in text:
        if character.isalpha() or character == " ":
            good += 1
    return good / max(len(text), 1)


# ----------------------------------------------------------------------------------------------- data

def load_chunks(chunks_file: Path) -> list[dict]:
    chunks = []
    for rec in read_records(chunks_file):
        if rec["error"]:
            continue
        ocr_pages = set(rec.get("ocr_page_numbers", []))
        for c in rec["chunks"]:
            scanned = False
            for page in range(c["page_start"], c["page_end"] + 1):
                if page in ocr_pages:
                    scanned = True
            chunks.append({"tender_id": rec["tender_id"], "file": Path(rec["rel_path"]).name, "rel_path": rec["rel_path"],
                           "page": c["page_start"], "text": c["text"], "ocr": scanned})
    return chunks


def boilerplate_keys(chunks: list[dict]) -> set[str]:
    """Openings that 3 or more tenders share: standard forms, no evidence for one tender."""
    tenders_per_key = defaultdict(set)
    for c in chunks:
        tenders_per_key[norm(c["text"])[:150]].add(c["tender_id"])
    keys = set()
    for key, tenders in tenders_per_key.items():
        if len(tenders) >= 3:
            keys.add(key)
    return keys


def good_evidence(c: dict, boiler: set[str]) -> bool:
    text = c["text"]
    if not 500 <= len(text) <= 1500 or norm(text)[:150] in boiler or alpha_ratio(text) < 0.7:
        return False
    facts = len(DATE.findall(text)) + len(FACT_WORDS.findall(text)) + len(re.findall(r"\d+[.,]\d+", text))
    return facts >= 2


# ----------------------------------------------------------------------------------------------- records

def record(pair_id: str, split: str, category: str, tender_ids: list[str], files: list[str], pages: list[int],
           de: tuple[str, str], en: tuple[str, str], answerable: bool = True, ocr: bool = False, evidence: str = "") -> list[dict]:
    """One base question as two rows: German and English."""
    rows = []
    for lang, (question, answer) in (("de", de), ("en", en)):
        rows.append({"id": f"{pair_id}_{lang}", "pair_id": pair_id, "split": split, "question": question, "language": lang,
                     "category": category, "expected_answer": answer, "required_tender_ids": tender_ids,
                     "required_files": files, "required_pages": pages, "answerable": answerable,
                     "expected_refusal": not answerable, "ocr": ocr, "corpus_level": "full_L1",
                     "evidence": evidence, "verified_by_user": False})
    return rows


# ----------------------------------------------------------------------------------------------- LLM part

def ask_llm(model: str, chunk: dict, title: str) -> dict | None:
    import ollama
    tid = chunk["tender_id"]
    prompt = (
        f"Du bekommst einen Ausschnitt aus den Vergabeunterlagen der Ausschreibung {tid} ({title}).\n"
        "Schreibe EINE konkrete Frage, die sich nur mit diesem Ausschnitt beantworten lässt. Nenne die Ausschreibungsnummer "
        f"{tid} in der Frage. Übernimm keine ganzen Sätze aus dem Text. Gib die kurze, genaue Antwort aus dem Text.\n"
        'Antworte nur als JSON mit den Schlüsseln "frage", "antwort", "question_en", "answer_en" '
        "(die letzten beiden sind die englische Übersetzung).\n\n"
        f"AUSSCHNITT:\n{chunk['text']}"
    )
    try:
        reply = ollama.chat(model=model, messages=[{"role": "user", "content": prompt}], format="json",
                            options={"temperature": 0.3, "num_ctx": 4096})
        parsed = json.loads(reply["message"]["content"])
        data = {}
        for key in ("frage", "antwort", "question_en", "answer_en"):
            data[key] = str(parsed[key]).strip()
    except Exception as e:  # noqa: BLE001
        print(f"  LLM problem: {type(e).__name__}: {e}", file=sys.stderr)
        return None
    if not is_usable(data, tid, norm(chunk["text"])):
        return None
    return data


def is_usable(data: dict, tid: str, text: str) -> bool:
    """Checks on what the model wrote: nothing empty, tender named, short, no invented numbers, not copied."""
    if not all(data.values()):
        return False
    if tid not in data["frage"] or tid not in data["question_en"]:
        return False
    if len(data["frage"]) >= 300 or len(data["antwort"]) >= 300:
        return False
    for number in NUMBER.findall(data["antwort"]):
        if number.strip(".,") not in text:                # no invented numbers or dates
            return False
    question = data["frage"]
    for start in range(0, max(len(question) - 80, 1), 20):
        if question[start:start + 80] in text:            # a long piece copied from the text
            return False
    return True


# ----------------------------------------------------------------------------------------------- main

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--chunks-file", default=str(CFG.chunks_path))
    p.add_argument("--model", default=CFG.llm_model)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--out", default=str(OUT))
    p.add_argument("--no-llm", action="store_true", help="only the template questions (no model call; for a quick check)")
    args = p.parse_args()
    rng = random.Random(args.seed)

    meta = normalize_columns(pd.read_excel(CFG.metadata_path, dtype=str)).set_index("dtad_id")
    chunks = load_chunks(Path(args.chunks_file))
    boiler = boilerplate_keys(chunks)
    known_tenders = set()
    for c in chunks:
        if c["tender_id"] in meta.index:
            known_tenders.add(c["tender_id"])
    tenders = sorted(known_tenders)
    rng.shuffle(tenders)
    cut = round(len(tenders) * 2 / 3)
    pool = {"dev": tenders[:cut], "test": tenders[cut:]}
    print(f"{len(chunks)} chunks | {len(tenders)} tenders -> dev {len(pool['dev'])}, test {len(pool['test'])} | "
          f"{len(boiler)} boilerplate openings ignored")

    writer = QuestionWriter(meta, chunks, boiler, pool, rng, args)
    for split, quota in QUOTAS.items():
        writer.write_split(split, quota)
    rows = writer.rows

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps({"name": "g_de_en_48", "seed": args.seed, "note": "Generated; verify with evaluation/verify_questions.py",
                                          "questions": rows}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    per_group = defaultdict(int)
    for r in rows:
        per_group[(r["split"], r["language"])] += 1
    print(f"{len(rows)} questions written to {args.out}: {dict(per_group)}")


class QuestionWriter:
    """Writes the questions, one category after the other. The order matters: all draw from the same random numbers."""

    def __init__(self, meta, chunks, boiler, pool, rng, args):
        self.meta, self.chunks, self.boiler, self.pool, self.rng, self.args = meta, chunks, boiler, pool, rng, args
        self.rows: list[dict] = []
        self.count = 0                      # number of the last base question
        self.used: set[str] = set()         # one question per tender and category, for variety

        self.binding = {}                   # tender -> (date, file, page) of the binding period, first match in the text
        for c in chunks:
            m = BINDEFRIST.search(c["text"])
            if m and c["tender_id"] in meta.index and c["tender_id"] not in self.binding:
                self.binding[c["tender_id"]] = (m.group(1), c["file"], c["page"])

    def next_id(self) -> str:
        self.count += 1
        return f"q{self.count:02d}"

    def title(self, tid: str) -> str:
        return self.meta.loc[tid, "titel"]

    def authority(self, tid: str) -> str:
        row = self.meta.loc[tid]
        name = row.get("name_der_vergabestelle")
        if isinstance(name, str) and name.strip():
            text = norm(name)
        else:
            text = norm(str(row["vergabestelle_komplett"]))
        tokens = text.split()
        for i, token in enumerate(tokens):    # cut where the address starts: street word, house number, "Plz"
            starts_address = (re.search(r"(str\.?|straße|platz|allee|damm|gasse)[:,]?$", token, re.I)
                              or re.fullmatch(r"\d+[a-z]?,?", token) or token.lower().startswith(("plz", "postfach")))
            if i >= 2 and starts_address:
                return " ".join(tokens[:i])
        return text

    def pick(self, candidates, how_many):
        """The first `how_many` tenders that have no question yet."""
        chosen = []
        for tid in candidates:
            if tid not in self.used:
                chosen.append(tid)
        chosen = chosen[:how_many]
        self.used.update(chosen)
        return chosen

    def rows_of(self, split: str, category: str) -> int:
        found = 0
        for row in self.rows:
            if row["split"] == split and row["category"] == category:
                found += 1
        return found

    def write_split(self, split: str, quota: dict) -> None:
        tids = list(self.pool[split])
        self.rng.shuffle(tids)
        self.used = set()
        self.metadata_questions(split, tids, quota)
        self.id_questions(split, tids, quota)
        self.binding_questions(split, tids, quota)
        self.comparison_questions(split, tids, quota)
        self.unanswerable_questions(split, tids, quota)
        if not self.args.no_llm:
            self.llm_questions(split, quota, "llm_fact", want_ocr=False)
            self.llm_questions(split, quota, "scanned_page", want_ocr=True)

    def metadata_questions(self, split, tids, quota):
        for tid in self.pick(tids, quota["metadata"]):
            title, source = self.title(tid), f"cleaned_metadata.xlsx, DTAD-ID {tid}"
            if self.rows_of(split, "metadata") // 2 % 2 == 0:       # the two kinds take turns
                authority = self.authority(tid)
                self.rows += record(self.next_id(), split, "metadata", [tid], [], [],
                                    (f"Welche Vergabestelle schreibt die Ausschreibung „{title}“ ({tid}) aus?", authority),
                                    (f"Which contracting authority issued the tender “{title}” ({tid})?", authority),
                                    evidence=source)
            else:
                answer = f"{self.meta.loc[tid, 'region']}; {self.meta.loc[tid, 'verfahrensart']}"
                self.rows += record(self.next_id(), split, "metadata", [tid], [], [],
                                    (f"In welcher Region liegt die Ausschreibung „{title}“ ({tid}) und welche Verfahrensart wird verwendet?", answer),
                                    (f"In which region is the tender “{title}” ({tid}) located, and which procedure type is used?", answer),
                                    evidence=source)

    def id_questions(self, split, tids, quota):
        for tid in self.pick(tids, quota["exact_id"]):
            self.rows += record(self.next_id(), split, "exact_id", [tid], [], [],
                                (f"Worum geht es in der Ausschreibung DTAD-ID {tid}?", self.title(tid)),
                                (f"What is the tender with DTAD-ID {tid} about?", self.title(tid)),
                                evidence=f"cleaned_metadata.xlsx, DTAD-ID {tid}")

    def binding_questions(self, split, tids, quota):
        with_date = []
        for tid in tids:
            if tid in self.binding:
                with_date.append(tid)
        for tid in self.pick(with_date, quota["single_fact"]):
            date, file, page = self.binding[tid]
            title = self.title(tid)
            self.rows += record(self.next_id(), split, "single_fact", [tid], [file], [page],
                                (f"Bis wann ist der Bieter bei der Ausschreibung „{title}“ ({tid}) an sein Angebot gebunden?", f"Die Bindefrist endet am {date}."),
                                (f"Until which date is a bidder bound to their offer for the tender “{title}” ({tid})?", f"The binding period (Bindefrist) ends on {date}."),
                                evidence=f"{file} S.{page}: 'Bindefrist endet am {date}'")

    def comparison_questions(self, split, tids, quota):
        """"Which of two binding periods ends later?" - needs both documents."""
        pairs = []
        for tid in tids:
            if tid in self.binding and tid not in self.used:
                pairs.append(tid)
        for _ in range(quota["multi_document"]):
            found = self.two_different_dates(pairs)
            if not found:
                continue
            a, b = found
            self.used.update([a, b])
            pairs = [t for t in pairs if t not in (a, b)]
            self.add_comparison(split, a, b)

    def two_different_dates(self, pairs):
        for a in pairs:
            for b in pairs:
                if b != a and self.binding[b][0] != self.binding[a][0]:
                    return a, b
        return None

    def add_comparison(self, split, a, b):
        def year_month_day(tid):
            return tuple(reversed(self.binding[tid][0].split(".")))

        later = max((a, b), key=year_month_day)
        earlier = b if later == a else a
        later_date, earlier_date = self.binding[later][0], self.binding[earlier][0]
        title_a, title_b = self.title(a), self.title(b)
        self.rows += record(self.next_id(), split, "multi_document", [a, b],
                            [self.binding[a][1], self.binding[b][1]], [self.binding[a][2], self.binding[b][2]],
                            (f"Welche Bindefrist endet später: bei der Ausschreibung {a} („{title_a}“) oder bei {b} („{title_b}“)?",
                             f"{later} (Bindefrist {later_date}); die andere endet am {earlier_date}."),
                            (f"Which binding period ends later: for tender {a} (“{title_a}”) or for {b} (“{title_b}”)?",
                             f"{later} (binding period until {later_date}); the other ends on {earlier_date}."),
                            evidence="beide Dokumente nötig (Bindefrist je Ausschreibung)")

    def unanswerable_questions(self, split, tids, quota):
        """Questions the documents cannot answer: the result of the tender. The system has to say so."""
        for tid in self.pick(tids, quota["unanswerable"]):
            title = self.title(tid)
            if self.rows_of(split, "unanswerable") % 4 == 0:
                de = (f"Wer hat den Zuschlag für die Ausschreibung „{title}“ ({tid}) erhalten und mit welchem Angebotspreis?", "Nicht in den Vergabeunterlagen enthalten.")
                en = (f"Who was awarded the contract for the tender “{title}” ({tid}) and at what bid price?", "Not contained in the tender documents.")
                why = "Die Vergabeunterlagen enthalten die Ausschreibung, nicht das Ergebnis. Bitte prüfen."
            else:
                de = (f"Wie viele Unternehmen haben ein Angebot für die Ausschreibung „{title}“ ({tid}) abgegeben?", "Nicht in den Vergabeunterlagen enthalten.")
                en = (f"How many companies submitted a bid for the tender “{title}” ({tid})?", "Not contained in the tender documents.")
                why = "Die Vergabeunterlagen enthalten keine Angaben zu eingegangenen Angeboten. Bitte prüfen."
            self.rows += record(self.next_id(), split, "unanswerable", [tid], [], [], de, en, answerable=False, evidence=why)

    def llm_questions(self, split, quota, category, want_ocr):
        """Questions a local model writes from one passage (scanned passages for the OCR category)."""
        candidates = []
        for c in self.chunks:
            if c["tender_id"] in self.pool[split] and c["ocr"] == want_ocr and good_evidence(c, self.boiler):
                candidates.append(c)
        self.rng.shuffle(candidates)
        made, tried = 0, 0
        seen_tenders = set()
        if category == "scanned_page":
            seen_tenders = set(self.used)
        for c in candidates:
            if made >= quota[category] or tried >= 40:
                break
            if c["tender_id"] in seen_tenders:
                continue
            tried += 1
            data = ask_llm(self.args.model, c, self.title(c["tender_id"]))
            if not data:
                continue
            seen_tenders.add(c["tender_id"])
            made += 1
            scanned_note = " (gescannt, OCR)" if want_ocr else ""
            self.rows += record(self.next_id(), split, "scanned_page" if want_ocr else "single_fact", [c["tender_id"]], [c["file"]], [c["page"]],
                                (data["frage"], data["antwort"]), (data["question_en"], data["answer_en"]), ocr=want_ocr,
                                evidence=f"{c['file']} S.{c['page']}{scanned_note}: {norm(c['text'])[:160]}")
        print(f"{split}/{category}: {made}/{quota[category]} written ({tried} chunks tried)")


if __name__ == "__main__":
    sys.exit(main())
