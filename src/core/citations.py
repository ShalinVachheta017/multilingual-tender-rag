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
    return f"[{name}:p{start}]" if end in (None, start) else f"[{name}:p{start}-{end}]"


def context_hits(hits: List[Hit], max_chars: int) -> List[Hit]:
    """The hits that fit in the prompt: whole chunks, best first, until the budget is used (never cut in half)."""
    kept, used = [], 0
    for h in hits:
        size = len(cite(h)) + len(h.text.strip()) + 1
        if not h.text.strip():
            continue
        if kept and used + size > max_chars:
            break
        kept.append(h)
        used += size
    return kept


def build_sources(hits: List[Hit], max_chars: int) -> List[Source]:
    """Number what goes into the prompt: stored key facts, then the tender's table row, then the passages.

    Title, authority, place and procedure live in the metadata table, not in the PDF text, so without the row
    "who issues tender X?" cannot be answered.
    """
    kept, cards = context_hits(hits, max_chars), {}
    for h in kept:
        tid = h.payload.get("dtad_id")
        facts = " | ".join(f"{label}: {str(h.payload[k]).strip()}" for k, label in META_FIELDS if h.payload.get(k))
        if tid and facts:
            cards.setdefault(tid, facts)
    items = [(cite(h)[1:-1], h.text.strip(), h) for h in kept if h.payload.get("fact")]
    items += [(f"Ausschreibungsdaten {tid}", facts, None) for tid, facts in cards.items()]
    items += [(cite(h)[1:-1], h.text.strip(), h) for h in kept if not h.payload.get("fact")]
    return [Source(n, *item) for n, item in enumerate(items, start=1)]


def render_sources(sources: List[Source]) -> str:
    def block(s: Source) -> str:
        tid = s.hit.payload.get("dtad_id") if s.hit else None
        return f"[{s.number}]{f' Ausschreibung {tid}' if tid else ' ' + s.label if not s.hit else ''}\n{s.text}"
    return "\n\n---\n\n".join(map(block, sources)) or "(no context)"


def split_quote(text: str) -> tuple[str, str]:
    """(answer, quote) from the model's reply; the quote is empty when it gave none."""
    m = QUOTE_LINE.search(text)
    if not m:
        return text.strip(), ""
    quote = _REF.sub("", text[m.end():]).strip().split("\n")[0]
    return text[:m.start()].strip(), quote.strip(" \"'„“”«»*`")


def _numbers(text: str, ignore: str = "") -> List[str]:
    known = {squash(n) for n in _NUMBER.findall(ignore)}
    counted = set(_WITH_UNIT.findall(text))      # a single digit counts only with a unit: "5 years", not "option 5"
    return [n for n in dict.fromkeys(squash(x) for x in _NUMBER.findall(text)) if (len(n) > 1 or n in counted) and n not in known]


def best_line(source: Source, answer: str, question: str) -> str:
    """The line of the source that shares most with the answer, for when the model gave no usable quote."""
    numbers = _numbers(answer, question)
    words = {squash(w) for w in re.findall(r"[^\W\d_]{4,}", answer)}

    def score(line: str) -> int:
        body = squash(line)
        return 3 * sum(find_squashed(n, body) >= 0 for n in numbers) + sum(w in body for w in words)
    lines = [ln.strip() for ln in re.split(r"\n| \| ", source.text) if len(squash(ln)) >= 4]
    best = max(lines, key=score, default="")
    return best[:300] if best and score(best) > 0 else ""


def resolve(model_text: str, question: str, sources: List[Source]) -> Resolved:
    answer, quote = split_quote(model_text)
    answer = _OWN_CITATION.sub("", answer).strip()
    by_number = {s.number: s for s in sources}
    cited = [by_number[n] for m in _REF.finditer(answer) for n in map(int, re.findall(r"\d+", m[1])) if n in by_number]
    cited = list({s.number: s for s in cited}.values())
    plain = _REF.sub("", answer)

    holders = [s for s in sources if contains(s.text, quote)]          # where the quote really stands
    proof = next((s for s in cited if s in holders), holders[0] if holders else None)
    moved = proof is not None and proof not in cited
    if moved:
        cited = [proof]
    numbers = _numbers(plain, question)
    bodies = {s.number: squash(s.text) for s in sources}
    if not cited and numbers:                                           # no source named: the first one that holds every number
        cited = [s for s in sources if all(find_squashed(n, bodies[s.number]) >= 0 for n in numbers)][:1]

    citations, unknown = [], [n for n in numbers if not any(find_squashed(n, bodies[s.number]) >= 0 for s in cited)]
    for s in cited:
        own_quote = quote if s is proof else best_line(s, plain, question)
        pl = s.hit.payload if s.hit else {}
        citations.append({"label": s.label, "quote": own_quote, "quoted_by_model": s is proof, "tender_id": pl.get("dtad_id") or None,
                          "rel_path": pl.get("rel_path"), "collection": pl.get("collection"),
                          "page_start": pl.get("page_start"), "page_end": pl.get("page_end")})
    # verified = the model's own quote stands in the source and no number in the answer is missing from the sources it cites.
    # A number alone proves nothing ("06.04.2023" stands on every page), except in a stored key fact, where the line is the evidence.
    # It says the quote is real, NOT that the answer is right: a real quote can still answer another question.
    from_facts = bool(numbers) and all(s.hit is not None and s.hit.payload.get("fact") for s in cited)
    verified = bool(cited) and not unknown and (proof is not None or from_facts)

    labels = {s.number: f"[{s.label}]" for s in cited}
    if moved:
        text = plain
    else:
        text = _REF.sub(lambda m: "".join(" " + labels[n] for n in map(int, re.findall(r"\d+", m[1])) if n in labels), answer)
    if citations and not any(lb in text for lb in labels.values()):
        text = f"{text.rstrip()} {' '.join(labels.values())}"
    return Resolved(text.strip(), citations, verified)
