"""Key facts of every tender (its deadlines), read once from the documents at indexing time.

    python scripts/data_processing/extract_facts.py       # writes data/state/facts_<collection>.json

German tender forms write these dates in a handful of fixed ways ("Bindefrist endet am 03.06.2023"). A small model often
picks the wrong date from a page that holds several, so a question about such a date gets the exact line as its first source.
Each fact keeps its file, page and the line it came from. When documents of one tender disagree, every value is kept.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache
from typing import Any, Dict, List, Sequence

from .config import CFG

_DATE = r"(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4}|\d{2})(?!\d)"
# only these words may stand between the name of a deadline and its date, so "Bindefrist: / Bauzeit: 20.03." is not a match
_GAP = r"(?:[\s:*),.(]|\b(?:endet|läuft|ab|am|bis|zum|ist|der|und|Datum|Submissionstermin|Uhrzeit|spätestens)\b){0,14}"


def _written(label: str) -> re.Pattern:
    return re.compile(rf"(?<![a-zäöü])(?:{label}){_GAP}{_DATE}", re.I)


FIELDS: Dict[str, Dict[str, Any]] = {
    "binding": {"label": "Bindefrist endet am", "written": _written("Bindefrist|Zuschlagsfrist|Zuschlags- und Bindefrist"),
                "asked": re.compile(r"bindefrist|zuschlagsfrist|gebunden|binding period|bound (?:to|by)|bid validity|(?:offer|bid)s? valid", re.I)},
    "submission": {"label": "Angebotsfrist endet am", "written": _written("Ablauf der Angebotsfrist|Angebotsfrist|Einreichungstermin|Abgabetermin"),
                   "asked": re.compile(r"angebotsfrist|abgabefrist|abgabetermin|einreichungsfrist|submission (?:deadline|date|period)|"
                                       r"(?:bis wann|until when|by when|when|wann)[^?]*(?:angebot[^?]*(?:eingereicht|abgegeben|abgeben|einreichen)|submit|(?:bid|offer)s?[^?]* due)", re.I)},
    "opening": {"label": "Eröffnungstermin", "written": _written("Eröffnungstermin|Öffnungstermin"),
                "asked": re.compile(r"eröffnungstermin|öffnungstermin|angebotsöffnung|(?:bid|tender) opening|opening (?:date|of)", re.I)},
}


def extract(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The facts in one prepared document (see prepare.py): field, date, page range and the line as written."""
    facts, seen = [], set()
    for chunk in record["chunks"]:
        for field, spec in FIELDS.items():
            for m in spec["written"].finditer(chunk["text"]):
                day, month, year = int(m[1]), int(m[2]), int(m[3])
                if not (1 <= day <= 31 and 1 <= month <= 12):
                    continue
                value = f"{day:02d}.{month:02d}.{year + 2000 if year < 100 else year}"
                if (field, value) not in seen:                       # overlapping chunks repeat the same line
                    seen.add((field, value))
                    facts.append({"field": field, "value": value, "quote": " ".join(m.group().split()), "rel_path": record["rel_path"],
                                  "page_start": chunk["page_start"], "page_end": chunk["page_end"]})
    return facts


def by_support(facts: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One entry per value, the value found in most documents first."""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for f in facts:
        groups.setdefault(f["value"], []).append(f)
    return [{**g[0], "documents": len({f["rel_path"] for f in g})} for g in
            sorted(groups.values(), key=lambda g: -len({f["rel_path"] for f in g}))]


def facts_path(collection: str):
    return CFG.state_dir / f"facts_{collection}.json"


@lru_cache(maxsize=8)
def load(collection: str) -> Dict[str, List[Dict[str, Any]]]:
    path = facts_path(collection)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def asked_fields(question: str) -> List[str]:
    return [name for name, spec in FIELDS.items() if spec["asked"].search(question)]


_QUOTED = re.compile(r'[„“”"«»][^„“”"«»]*[„“”"«»]')


_ASKS_A_DATE = re.compile(r"^\W*(?:(?:bis|zu|ab|an|am|until|by|on)\s+)?(?:wann|when|(?:welche\w*|which|what|was)(?:\s+(?:is|ist|the|die|der|das))*\s+"
                          r"(?:date|day|datum|tag|deadline|\w*frist|\w*termin|binding|bid|submission|offer|opening))\b", re.I)
_ASKS_MORE = re.compile(r"\b(?:und|and|sowie|wie|wo|wer|how|where|who|why|warum|vor|nach|before|after)\b", re.I)
_EARLIEST = re.compile(r"früher|früheste|zuerst|earlier|earliest|first|sooner", re.I)


def only_about_dates(question: str) -> bool:
    """True when the stored dates are all the question needs."""
    # ponytail: a word test, strict on purpose: when in doubt the model reads the passages; a trained router if questions get more varied
    bare = _QUOTED.sub(" ", question)
    return bool(asked_fields(bare) and _ASKS_A_DATE.search(bare) and not _ASKS_MORE.search(bare))


_SAY = {"de": {"binding": "Die Bindefrist endet am {}", "submission": "Die Angebotsfrist endet am {}", "opening": "Der Eröffnungstermin ist am {}",
               "latest": "späteres Datum", "earliest": "früheres Datum", "same": "gleiches Datum", "differ": "die Unterlagen nennen verschiedene Daten"},
        "en": {"binding": "The binding period (Bindefrist) ends on {}", "submission": "The submission deadline (Angebotsfrist) is {}",
               "opening": "The bid opening (Eröffnungstermin) is on {}",
               "latest": "later date", "earliest": "earlier date", "same": "same date", "differ": "the documents give different dates"}}


def direct_answer(question: str, tender_ids: Sequence[str], facts: Sequence[Dict[str, Any]], lang: str) -> str:
    """The answer to a pure deadline question, written by code: reading and comparing stored dates needs no model.

    `facts` are numbered in order, "[1]" is the first. Empty when a date is missing, so the model reads the passages instead.
    """
    fields = asked_fields(_QUOTED.sub(" ", question))
    if not tender_ids or not only_about_dates(question):
        return ""
    say, parts = _SAY[lang], []
    for field in fields:
        rows = []
        for tid in tender_ids:
            found = [(f["value"], n) for n, f in enumerate(facts, start=1) if f["tender_id"] == tid and f["field"] == field]
            if not found:
                return ""
            rows.append((tid, found))
        clear = len(rows) > 1 and all(len(found) == 1 for _, found in rows)
        day = lambda row: row[1][0][0].split(".")[::-1]  # noqa: E731
        if clear:
            rows.sort(key=day, reverse=not _EARLIEST.search(question))
        days = sorted(map(day, rows))
        for tid, found in rows:
            text = say[field].format(", ".join(f"{value} [{n}]" for value, n in found))
            notes = [say["differ"]] if len(found) > 1 else []
            if clear and day((tid, found)) in (days[0], days[-1]):
                notes.append(say["same" if days[0] == days[-1] else "latest" if day((tid, found)) == days[-1] else "earliest"])
            parts.append((f"{tid}: " if len(rows) > 1 else "") + text + (f" ({', '.join(notes)})" if notes else "") + ".")
    return "\n".join(parts)


def facts_for(question: str, tender_ids: Sequence[str], collection: str, per_field: int = 2) -> List[Dict[str, Any]]:
    """The stored facts that answer a question about a deadline of the named tenders (empty for every other question)."""
    store = load(collection)
    return [{**f, "tender_id": tid} for tid in tender_ids for field in asked_fields(_QUOTED.sub(" ", question))
            for f in by_support([f for f in store.get(tid, []) if f["field"] == field])[:per_field]]
