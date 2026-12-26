"""Citations the reader can trust.

The model decides WHICH source it used and quotes the words that prove the answer. It never writes a file name:

    sources = build_sources(hits, max_chars)      # numbered passages for the prompt: [1], [2], ...
    done = resolve(model_text, question, sources) # "... [2]" + "ZITAT: ..."  ->  "... [offer.pdf:p4]" + checked quote

`resolve` looks the quote up in the source, moves the citation when the quote stands in another source, puts in the real
file and page, and says whether the evidence was found (`verified`). A source that does not exist cannot be cited.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import PureWindowsPath
from typing import Any, Dict, List, Optional

from .guard import without_orders
from .retrieval import Hit
from .textmatch import contains, find_squashed, squash

META_FIELDS = [("titel", "Titel"), ("vergabestelle_komplett", "Vergabestelle"), ("region", "Ort"),
               ("verfahrensart", "Verfahrensart"), ("auftragsart", "Auftragsart"), ("datum", "Datum")]
QUOTE_LINE = re.compile(r"\s*[*_`#>-]*\s*\b(?:ZITAT|QUOTE|CITATION)\b[*_`]*\s*:[*_`]*\s*", re.I)
_REF = re.compile(r"\s*\[\s*(?:(?:Quelle|Source|Nr\.?)\s*)?(\d{1,2}(?:\s*[,;]\s*(?:(?:Quelle|Source)\s*)?\d{1,2})*)\s*\]", re.I)
_OWN_CITATION = re.compile(r"\s*\[[^\[\]]*\.(?:pdf|docx?|docm|xlsx?|xlsm|x83)\b[^\[\]]*\]", re.I)   # a file name written by the model itself
_NUMBER = re.compile(r"\d[\d.,:/]*\d|\d")
_WITH_UNIT = re.compile(r"(?<![\d.,])(\d)\s*-?\s*(?:%|€|(?:jahr|monat|woche|tag|stunde|year|month|week|day|hour|prozent|percent|euro|stück|piece)\w*|(?:mm|cm|m|km|kg|t|kw|kwh|h)\b|m²|m³)", re.I)


@dataclass
class Source:
    number: int
    label: str                  # what the reader sees: file.pdf:p3, or Ausschreibungsdaten 20047479
    text: str
    hit: Optional[Hit] = None   # None for the tender's row in the metadata table


@dataclass
class Resolved:
    text: str
    citations: List[Dict[str, Any]] = field(default_factory=list)
    verified: bool = False


def cite(hit: Hit) -> str:
    # the stored path may be a Windows path; PureWindowsPath splits on \ and / on any OS (Linux Path would not)
    name = PureWindowsPath(hit.payload.get("rel_path") or hit.source or "").name or "source"
    start, end = hit.payload.get("page_start"), hit.payload.get("page_end")
    if start is None:
        return f"[{name}]"
    if end in (None, start):
        return f"[{name}:p{start}]"
    return f"[{name}:p{start}-{end}]"


def context_hits(hits: List[Hit], max_chars: int) -> List[Hit]:
    """The hits that fit in the prompt: whole chunks, best first, until the budget is used (never cut in half)."""
    kept = []
    used = 0
    for hit in hits:
        if not hit.text.strip():
            continue
        size = len(cite(hit)) + len(hit.text.strip()) + 1
        if kept and used + size > max_chars:         # the first passage is always kept
            break
        kept.append(hit)
        used += size
    return kept


def build_sources(hits: List[Hit], max_chars: int) -> List[Source]:
    """Number what goes into the prompt: stored key facts, then the tender's table row, then the passages.

    Title, authority, place and procedure live in the metadata table, not in the PDF text, so without the row
    "who issues tender X?" cannot be answered.
    """
    kept = context_hits(hits, max_chars)

    # One table row per tender.
    cards = {}
    for hit in kept:
        tender_id = hit.payload.get("dtad_id")
        fields = []
        for key, label in META_FIELDS:
            if hit.payload.get(key):
                fields.append(f"{label}: {str(hit.payload[key]).strip()}")
        if tender_id and fields and tender_id not in cards:
            cards[tender_id] = " | ".join(fields)

    # (label, text, hit) in the order they are numbered.
    items = []
    for hit in kept:
        if hit.payload.get("fact"):
            items.append((cite(hit)[1:-1], hit.text.strip(), hit))
    for tender_id, card in cards.items():
        items.append((f"Ausschreibungsdaten {tender_id}", card, None))
    for hit in kept:
        if not hit.payload.get("fact"):
            items.append((cite(hit)[1:-1], hit.text.strip(), hit))

    sources = []
    for number, (label, text, hit) in enumerate(items, start=1):
        sources.append(Source(number, label, text, hit))
    return sources


def render_sources(sources: List[Source]) -> str:
    """The numbered sources as text for the prompt."""
    blocks = []
    for source in sources:
        heading = f"[{source.number}]"
        if source.hit is None:
            heading += " " + source.label            # the tender's table row
        else:
            tender_id = source.hit.payload.get("dtad_id")
            if tender_id:
                heading += f" Ausschreibung {tender_id}"
        blocks.append(f"{heading}\n{without_orders(source.text)}")
    if not blocks:
        return "(no context)"
    return "\n\n---\n\n".join(blocks)


def split_quote(text: str) -> tuple[str, str]:
    """(answer, quote) from the model's reply; the quote is empty when it gave none."""
    m = QUOTE_LINE.search(text)
    if not m:
        return text.strip(), ""
    quote = _REF.sub("", text[m.end():]).strip().split("\n")[0]
    return text[:m.start()].strip(), quote.strip(" \"'„“”«»*`")


def _numbers(text: str, ignore: str = "") -> List[str]:
    """The numbers in the text that are worth checking, without those in `ignore`."""
    known = set()
    for number in _NUMBER.findall(ignore):
        known.add(squash(number))
    counted = set(_WITH_UNIT.findall(text))      # a single digit counts only with a unit: "5 years", not "option 5"
    result = []
    for found in _NUMBER.findall(text):
        number = squash(found)
        if number in result or number in known:
            continue
        if len(number) > 1 or number in counted:
            result.append(number)
    return result


def best_line(source: Source, answer: str, question: str) -> str:
    """The line of the source that shares most with the answer, for when the model gave no usable quote."""
    numbers = _numbers(answer, question)
    words = set()
    for word in re.findall(r"[^\W\d_]{4,}", answer):
        words.add(squash(word))

    best = ""
    best_points = 0
    for line in re.split(r"\n| \| ", source.text):
        line = line.strip()
        body = squash(line)
        if len(body) < 4:
            continue
        points = 0
        for number in numbers:
            if find_squashed(number, body) >= 0:
                points += 3                          # a matching number says more than a matching word
        for word in words:
            if word in body:
                points += 1
        if points > best_points:
            best = line
            best_points = points
    return best[:300]


def resolve(model_text: str, question: str, sources: List[Source]) -> Resolved:
    """Turn the model's "answer [2] + quote" into text with real file and page, and check the quote."""
    answer, quote = split_quote(model_text)
    answer = _OWN_CITATION.sub("", answer).strip()

    # 1. Which sources did the model name? Numbers that do not exist are ignored.
    by_number = {}
    for source in sources:
        by_number[source.number] = source
    cited = []
    for match in _REF.finditer(answer):
        for digits in re.findall(r"\d+", match[1]):
            source = by_number.get(int(digits))
            if source is not None and source not in cited:
                cited.append(source)
    plain = _REF.sub("", answer)

    # 2. Where does the quote really stand? If in another source than the named one, move the citation there.
    holders = []
    for source in sources:
        if contains(source.text, quote):
            holders.append(source)
    proof = None
    for source in cited:
        if source in holders:
            proof = source
            break
    if proof is None and holders:
        proof = holders[0]
    moved = proof is not None and proof not in cited
    if moved:
        cited = [proof]

    # 3. No source named: take the first one that holds every number of the answer.
    numbers = _numbers(plain, question)
    bodies = {}
    for source in sources:
        bodies[source.number] = squash(source.text)
    if not cited and numbers:
        for source in sources:
            has_all = True
            for number in numbers:
                if find_squashed(number, bodies[source.number]) < 0:
                    has_all = False
            if has_all:
                cited = [source]
                break

    # 4. Numbers of the answer that no cited source holds.
    unknown = []
    for number in numbers:
        found = False
        for source in cited:
            if find_squashed(number, bodies[source.number]) >= 0:
                found = True
        if not found:
            unknown.append(number)

    # 5. The citation details for the web page.
    citations = []
    for source in cited:
        if source is proof:
            own_quote = quote
        else:
            own_quote = best_line(source, plain, question)
        if source.hit:
            payload = source.hit.payload
        else:
            payload = {}
        citations.append({"label": source.label, "quote": own_quote, "quoted_by_model": source is proof,
                          "tender_id": payload.get("dtad_id") or None, "rel_path": payload.get("rel_path"),
                          "collection": payload.get("collection"), "page_start": payload.get("page_start"),
                          "page_end": payload.get("page_end")})

    # verified = the model's own quote stands in the source and no number in the answer is missing from the sources it cites.
    # A number alone proves nothing ("06.04.2023" stands on every page), except in a stored key fact, where the line is the evidence.
    # It says the quote is real, NOT that the answer is right: a real quote can still answer another question.
    from_facts = bool(numbers)
    for source in cited:
        if source.hit is None or not source.hit.payload.get("fact"):
            from_facts = False
    verified = bool(cited) and not unknown and (proof is not None or from_facts)

    # 6. Replace "[2]" in the answer with "[file.pdf:p4]".
    labels = {}
    for source in cited:
        labels[source.number] = f"[{source.label}]"

    def real_labels(match):
        result = ""
        for digits in re.findall(r"\d+", match[1]):
            if int(digits) in labels:
                result += " " + labels[int(digits)]
        return result

    if moved:
        text = plain
    else:
        text = _REF.sub(real_labels, answer)
    has_label = False
    for label in labels.values():
        if label in text:
            has_label = True
    if citations and not has_label:
        text = f"{text.rstrip()} {' '.join(labels.values())}"
    return Resolved(text.strip(), citations, verified)
