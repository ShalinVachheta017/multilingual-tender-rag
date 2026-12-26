"""Key facts of every tender (its deadlines), read once from the documents at indexing time.

    python scripts/data_processing/extract_facts.py       # writes data/state/facts_<collection>.json

German tender forms write these dates in a handful of fixed ways ("Bindefrist endet am 03.06.2023"). A small model often
picks the wrong date from a page that holds several, so a question about such a date gets the exact line as its first source.
Each fact keeps its file, page and the line it came from. When documents of one tender disagree, every value is kept.

HOW TO READ THIS FILE: three jobs, in this order.

    1. At indexing time   extract()        "Bindefrist endet am: 9.6.23"  ->  binding = 09.06.2023, with file and page
    2. At question time   facts_for()      "Bis wann gilt die Bindefrist von 20047479?"  ->  that stored line
                          direct_answer()  the whole answer as a sentence, without the language model
    3. Separately         table_values()   "Who issued tender X?" -> the value from the tender's table row

The rule everywhere: when in doubt, return nothing. Then the model reads the passages instead.
"""
from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from typing import Any, Dict, List, Sequence

from .config import CFG

logger = logging.getLogger(__name__)
# A date: day.month.year, the year with 2 or 4 digits.
_DATE = r"(\d{1,2})\.\s?(\d{1,2})\.\s?(\d{4}|\d{2})(?!\d)"
# only these words may stand between the name of a deadline and its date, so "Bindefrist: / Bauzeit: 20.03." is not a match
_GAP = r"(?:[\s:*),.(]|\b(?:endet|läuft|ab|am|bis|zum|ist|der|und|Datum|Submissionstermin|Uhrzeit|spätestens)\b){0,14}"


# The pattern "name of the deadline, a few filler words, a date".
def _written(label: str) -> re.Pattern:
    return re.compile(rf"(?<![a-zäöü])(?:{label}){_GAP}{_DATE}", re.I)


# The three deadlines. For each: how the answer names it, how a DOCUMENT writes it, how a QUESTION asks for it.
FIELDS: Dict[str, Dict[str, Any]] = {
    "binding": {"label": "Bindefrist endet am", "written": _written("Bindefrist|Zuschlagsfrist|Zuschlags- und Bindefrist"),
                "asked": re.compile(r"bindefrist|zuschlagsfrist|gebunden|binding period|bound (?:to|by)|bid validity|(?:offer|bid)s? valid", re.I)},
    "submission": {"label": "Angebotsfrist endet am", "written": _written("Ablauf der Angebotsfrist|Angebotsfrist|Einreichungstermin|Abgabetermin"),
                   "asked": re.compile(r"angebotsfrist|abgabefrist|abgabetermin|einreichungsfrist|submission (?:deadline|date|period)|"
                                       r"(?:bis wann|until when|by when|when|wann)[^?]*(?:angebot[^?]*(?:eingereicht|abgegeben|abgeben|einreichen)|submit|(?:bid|offer)s?[^?]* due)", re.I)},
    "opening": {"label": "Eröffnungstermin", "written": _written("Eröffnungstermin|Öffnungstermin"),
                "asked": re.compile(r"eröffnungstermin|öffnungstermin|angebotsöffnung|(?:bid|tender) opening|opening (?:date|of)", re.I)},
}


# JOB 1: READ THE DATES FROM A DOCUMENT.
def extract(record: Dict[str, Any]) -> List[Dict[str, Any]]:
    """The facts in one prepared document (see prepare.py): field, date, page range and the line as written."""
    facts = []
    seen = set()
    for chunk in record["chunks"]:
        for field, spec in FIELDS.items():
            for match in spec["written"].finditer(chunk["text"]):
                day, month, year = int(match[1]), int(match[2]), int(match[3])
                if not (1 <= day <= 31 and 1 <= month <= 12):
                    continue
                if year < 100:                                       # "23" means 2023
                    year += 2000
                value = f"{day:02d}.{month:02d}.{year}"
                if (field, value) in seen:                           # overlapping chunks repeat the same line
                    continue
                seen.add((field, value))
                facts.append({"field": field, "value": value, "quote": " ".join(match.group().split()),
                              "rel_path": record["rel_path"], "page_start": chunk["page_start"], "page_end": chunk["page_end"]})
    return facts


# Example: 3 files say 03.06. and 1 file says 10.06. -> 03.06. comes first, 10.06. is kept as well.
def by_support(facts: Sequence[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """One entry per value, the value found in most documents first."""
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for fact in facts:
        groups.setdefault(fact["value"], []).append(fact)

    entries = []
    for group in groups.values():
        files = set()
        for fact in group:
            files.add(fact["rel_path"])
        entries.append({**group[0], "documents": len(files)})

    def document_count(entry):
        return entry["documents"]

    return sorted(entries, key=document_count, reverse=True)


# The dates are stored in one JSON file per collection: data/state/facts_<collection>.json
def facts_path(collection: str):
    return CFG.state_dir / f"facts_{collection}.json"


def facts_version(collection: str) -> float:
    """When the facts file was written; 0 when there is none."""
    path = facts_path(collection)
    if not path.exists():
        return 0.0
    return path.stat().st_mtime


@lru_cache(maxsize=8)
def _load(collection: str, version: float) -> Dict[str, List[Dict[str, Any]]]:
    if not version:
        logger.warning("No stored dates for collection %s: run scripts/data_processing/extract_facts.py", collection)
        return {}
    return json.loads(facts_path(collection).read_text(encoding="utf-8"))


def load(collection: str) -> Dict[str, List[Dict[str, Any]]]:
    """The stored facts of every tender, read again when the file changes."""
    return _load(collection, facts_version(collection))


def asked_fields(question: str) -> List[str]:
    """Which stored dates the question asks for, for example ["submission"]."""
    fields = []
    for name, spec in FIELDS.items():
        if spec["asked"].search(question):
            fields.append(name)
    return fields


_QUOTED = re.compile(r'[„“”"«»][^„“”"«»]*[„“”"«»]')


# JOB 2: ANSWER A DEADLINE QUESTION. Code may answer alone only if all of this holds (only_about_dates):
#   it names a stored deadline, it STARTS by asking for a date, it asks nothing more
#   (no "and", "why", "after"), and it does not mean another date (bidder questions, start of works).
_ASKS_A_DATE = re.compile(r"^\W*(?:(?:bis|zu|ab|an|am|until|by|on)\s+)?(?:wann|when|(?:welche\w*|which|what|was)(?:\s+(?:is|ist|the|die|der|das))*\s+"
                          r"(?:date|day|datum|tag|deadline|\w*frist|\w*termin|binding|bid|submission|offer|opening))\b", re.I)
_ASKS_MORE = re.compile(r"\b(?:und|and|sowie|wie|wo|wer|how|where|who|why|warum|vor|nach|before|after)\b", re.I)
# another date than the stored one: bidder questions, documents handed in later, the start of a period
_OTHER_DATE = re.compile(r"\b(?:(?:bieter|rück)?fragen?|questions?|quer(?:y|ies)|referen[cz]\w*|nachweis\w*|proofs?|certificates?|unterlagen|documents?|"
                        r"beginn\w*|begin\w*|start\w*|verlänger\w*|exten\w*|geändert|changed)\b", re.I)
_EARLIEST = re.compile(r"früher|früheste|zuerst|earlier|earliest|first|sooner", re.I)


def only_about_dates(question: str) -> bool:
    """True when the stored dates are all the question needs."""
    # ponytail: a word test, strict on purpose: when in doubt the model reads the passages; a trained router if questions get more varied
    bare = _QUOTED.sub(" ", question)
    return bool(asked_fields(bare) and _ASKS_A_DATE.search(bare) and not _ASKS_MORE.search(bare) and not _OTHER_DATE.search(bare))


# The sentences of the answer, in both languages.
_SAY = {"de": {"binding": "Die Bindefrist endet am {}", "submission": "Die Angebotsfrist endet am {}", "opening": "Der Eröffnungstermin ist am {}",
               "latest": "späteres Datum", "earliest": "früheres Datum", "same": "gleiches Datum", "differ": "die Unterlagen nennen verschiedene Daten"},
        "en": {"binding": "The binding period (Bindefrist) ends on {}", "submission": "The submission deadline (Angebotsfrist) is {}",
               "opening": "The bid opening (Eröffnungstermin) is on {}",
               "latest": "later date", "earliest": "earlier date", "same": "same date", "differ": "the documents give different dates"}}


# Example, two tenders: "Which binding period ends later, A or B?"
#     B: The binding period ... ends on 09.06.2023 [2] (later date).
#     A: The binding period ... ends on 01.06.2023 [1] (earlier date).
def direct_answer(question: str, tender_ids: Sequence[str], facts: Sequence[Dict[str, Any]], lang: str) -> str:
    """The answer to a pure deadline question, written by code: reading and comparing stored dates needs no model.

    `facts` are numbered in order, "[1]" is the first. Empty when a date is missing, so the model reads the passages instead.
    """
    fields = asked_fields(_QUOTED.sub(" ", question))
    if not tender_ids or not only_about_dates(question):
        return ""
    say = _SAY[lang]

    def as_sortable(row):
        """(tender id, [(date, source number)]) -> ["2023", "06", "03"], so dates sort correctly."""
        first_date = row[1][0][0]
        return first_date.split(".")[::-1]

    sentences = []
    for field in fields:
        # For every tender: its stored values of this field, with their source numbers.
        rows = []
        for tender_id in tender_ids:
            found = []
            for number, fact in enumerate(facts, start=1):
                if fact["tender_id"] == tender_id and fact["field"] == field:
                    found.append((fact["value"], number))
            if not found:
                return ""
            rows.append((tender_id, found))

        # Two or more tenders with one date each can be compared.
        comparable = len(rows) > 1
        for tender_id, found in rows:
            if len(found) != 1:
                comparable = False
        if comparable:
            latest_first = not _EARLIEST.search(question)
            rows.sort(key=as_sortable, reverse=latest_first)
        all_days = sorted(as_sortable(row) for row in rows)

        for tender_id, found in rows:
            values = []
            for value, number in found:
                values.append(f"{value} [{number}]")
            sentence = say[field].format(", ".join(values))

            notes = []
            if len(found) > 1:
                notes.append(say["differ"])
            day = as_sortable((tender_id, found))
            if comparable and day in (all_days[0], all_days[-1]):
                if all_days[0] == all_days[-1]:
                    notes.append(say["same"])
                elif day == all_days[-1]:
                    notes.append(say["latest"])
                else:
                    notes.append(say["earliest"])

            if len(rows) > 1:
                sentence = f"{tender_id}: " + sentence
            if notes:
                sentence += f" ({', '.join(notes)})"
            sentences.append(sentence + ".")
    return "\n".join(sentences)


def facts_for(question: str, tender_ids: Sequence[str], collection: str, per_field: int = 2) -> List[Dict[str, Any]]:
    """The stored facts that answer a question about a deadline of the named tenders (empty for every other question)."""
    bare = _QUOTED.sub(" ", question)
    if _OTHER_DATE.search(bare):      # the stored deadline would only lead the model to a wrong answer
        return []
    store = load(collection)
    result = []
    for tender_id in tender_ids:
        for field in asked_fields(bare):
            matching = []
            for fact in store.get(tender_id, []):
                if fact["field"] == field:
                    matching.append(fact)
            for fact in by_support(matching)[:per_field]:
                result.append({**fact, "tender_id": tender_id})
    return result


# ─── The tender's row in the metadata table: issuer, title, place, procedure ──────────────────────────────────────────

# JOB 3: VALUES FROM THE TENDER TABLE (title, issuer, place, procedure).
_TABLE = {   # payload key: how a question asks for it (in the order of citations.META_FIELDS, so the quote follows the row)
    "titel": re.compile(r"\bworum geht\b|\babout\b|\btitel\b|\btitle\b", re.I),
    "vergabestelle_komplett": re.compile(r"\bvergabestelle\b|\bauftraggeber\b|\bcontracting authority\b|\bwho issued\b|\bwer schreibt\b", re.I),
    "region": re.compile(r"\bregion\b|\bort\b|\bwo\b|\bwhere\b", re.I),
    "verfahrensart": re.compile(r"\bverfahrensart\b|\bvergabeart\b|\bprocedure type\b|\btype of procedure\b", re.I),
}
# Every word of the question must be in this list, else the model answers.
_TABLE_WORDS = set("""
    worum geht es titel title about vergabestelle auftraggeber contracting authority who issued wer schreibt aus region ort wo where located
    verfahrensart vergabeart procedure type of used verwendet gilt wird liegt lautet hat has
    welche welcher welches welchem what which wie is ist was the der die das den dem in im with mit for für bei zu tender ausschreibung vergabe
    dtad id nummer number und and
""".split())
# The table holds the issuer's name and address in one cell. These three patterns cut the address off:
# _ADDRESS at labels ("Postanschrift"), _FORM_WORDS removes leftover form text, _STREET cuts at a street and number.
_ADDRESS = re.compile(r"[\s;,:-]*\b(?:Postanschrift|Adresse|Stra(?:ß|ss)e\b(?!\s*\d)|PLZ|Postleitzahl|Stadt/Ort|Ort\b|Land:|Telefon|Fax|E-Mail|Internet|URL|"
                      r"Bereich/Abteilung|Kontaktstelle|Zu H)", re.I)


_FORM_WORDS = re.compile(r"^\s*(?:Zur Angebotsabgabe/ Teilnahme auffordernde Stelle\s+)?(?:Kreiswappen\b|(?:Auftraggeber\b[\s:]*)?(?:Bezeichnung\b)?)[\s:]*")
_STREET = re.compile(r"[\s;,:-]+(?:St\.\s+)?(?:(?:Am|An der|An den|Auf der|Im|In der|Zum|Zur)\s+[A-ZÄÖÜ][\w-]+|[A-ZÄÖÜ][\w-]*\s+(?:Straße|Str\.|Allee|Platz|Ring|Weg)|"
                     r"[A-ZÄÖÜ][\w-]*(?:straße|str\.|strasse|gasse|platz|markt|damm|weg|allee|ring|ufer))\s*\d.*$", re.S)


def issuer_name(entry: str) -> str:
    """The authority without its address. Empty when the two cannot be told apart, so the model reads the entry instead."""
    name = _ADDRESS.split(_FORM_WORDS.sub("", entry), maxsplit=1)[0]
    name = _STREET.sub("", name).strip(" ;,:-")
    if re.search(r"\d|@|www\.", name) or len(name) > 120:
        return ""
    return name


def table_values(question: str, row: Dict[str, Any]) -> List[str]:
    """The values a question about the tender's table row asks for, or [] when it asks anything else.

    Strict on purpose: every word of the question must be a known one, so "Which e-mail has the Vergabestelle?" goes to the model.
    """
    bare = _QUOTED.sub(" ", question)
    fields = []
    for key, asked in _TABLE.items():
        if asked.search(bare):
            fields.append(key)
    words = set(re.findall(r"[^\W\d_]+", bare.lower()))
    if not words <= _TABLE_WORDS:                        # a word we do not know
        return []
    if not fields:
        return []
    # Two fields only when joined by "and": "where is the authority?" is neither field.
    if len(fields) > 1 and not re.search(r"\b(?:und|and)\b", bare, re.I):
        return []

    values = []
    for key in fields:
        value = str(row.get(key) or "")
        if key == "vergabestelle_komplett":
            value = issuer_name(value)
        else:
            value = value.strip()
        if not value:
            return []
        values.append(value)
    return values
