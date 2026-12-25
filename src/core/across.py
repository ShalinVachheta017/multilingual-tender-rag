"""Questions about the whole tender library, answered by code: filters, counts, first and last deadline.

    across("Which tenders in Leipzig have a submission deadline in April 2023?", tenders())

Search finds the best few passages, so it can never count or say "none". This reads the tender table and the stored dates instead.
Strict on purpose: every word of the question must be understood (a town, a kind, a trade, a date, a word from a title), else
the result is None and the question takes the normal way. A filter that was ignored would give a wrong list that looks right.
"""
from __future__ import annotations

import calendar
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field as dataclass_field
from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from .facts import asked_fields

Tender = Dict[str, Any]

_ASKS = re.compile(r"\b(?:which|what|list|show|find|how many|are there|is there|welche\w*|wie ?viele|zeig\w*|liste|nenne|gibt es|finde)\b", re.I)
_MANY = re.compile(r"\b(?:tenders|calls for (?:bids|tenders)|ausschreibungen)\b|\b(?:which|welche) (?:tender|ausschreibung)\b", re.I)
_COUNT = re.compile(r"\bhow many\b|\bwie ?viele\b", re.I)
_EARLIEST = re.compile(r"\b(?:earliest|first|soonest|früheste\w*|zuerst|als erste\w*)\b", re.I)
_LATEST = re.compile(r"\b(?:latest|last|späteste\w*|zuletzt|als letzte\w*)\b", re.I)
_PUBLISHED = re.compile(r"\b(?:published|veröffentlicht\w*)\b", re.I)
_TODAY = re.compile(r"\b(?:still open|currently open|open now|noch offen\w*|aktuell offen\w*)\b", re.I)

_MONTHS = {m: n for n, names in enumerate(["january januar jan", "february februar feb", "march märz mär", "april apr", "may mai", "june juni jun", "july juli jul",
           "august aug", "september sep", "october oktober oct okt", "november nov", "december dezember dec dez"], 1) for m in names.split()}
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
_WHEN = re.compile(rf"\b(?P<d>\d{{1,2}})\.\s?(?P<m>\d{{1,2}})\.\s?(?P<y>\d{{4}})\b|\b(?P<iy>\d{{4}})-(?P<im>\d\d)-(?P<id>\d\d)\b"
                   rf"|(?:\b(?P<nd>\d{{1,2}})(?:\.|st|nd|rd|th)?\s+)?\b(?P<name>{_MONTH})\b\.?(?:\s+(?P<ed>\d{{1,2}})(?:st|nd|rd|th)?\b(?=,|\s+\d{{4}}))?(?:,?\s+(?P<ny>\d{{4}}))?\b"
                   r"|\b(?P<year>20\d\d)\b", re.I)
_BEFORE = re.compile(r"\b(?:before|vor)(?: dem| the)?\s*$", re.I)
_UNTIL = re.compile(r"\b(?:until|till|by|bis)(?: zum| the)?\s*$", re.I)
_AFTER = re.compile(r"\b(?:after|nach)(?: dem| the)?\s*$", re.I)
_SINCE = re.compile(r"\b(?:from|since|ab|seit)(?: dem| the)?\s*$", re.I)

KINDS = {"construction": re.compile(r"\b(?:construction(?: works?)?|works contracts?|bauaufträge\w*|bauleistung\w*|bauausschreibung\w*)\b", re.I),
         "services": re.compile(r"\b(?:services?(?: contracts?)?|dienstleistung\w*)\b", re.I),
         "supplies": re.compile(r"\b(?:suppl(?:y|ies)(?: contracts?)?|lieferauftr\w*|lieferaufträge\w*|lieferleistung\w*|lieferungen)\b", re.I)}

# How a trade is asked for (German or English) -> how the title or the category of the table writes it.
# ponytail: a hand-written list; a trade that is missing here is still found when its German word stands in a title or category
TRADES = [(re.compile(rf"\b(?:{asked})\b", re.I), re.compile(written, re.I)) for asked, written in [
    (r"roof\w*|dach(?:decker|deck|bau|abdichtungs)?-?(?:arbeiten|sanierung\w*)?", r"dachdeck|dacherdeck|dachabdicht"),
    (r"paint\w*|maler\w*|anstrich\w*", r"maler|anstrich|lackier"),
    (r"scaffold\w*|gerüst\w*", r"gerüst"),
    (r"roads?|road ?(?:works?|building|construction|repairs?)?|street works?|straßen(?:bau\w*|arbeiten|sanierung)?", r"straßen(?:bau|erneuer)|bundesstraße|straße\b"),
    (r"cleaning|reinigung\w*|gebäudereinigung", r"(?<!ve)reinigung(?!sarbeiten)"),
    (r"carpent\w*|joinery|tischler\w*|schreiner\w*|zimmerer\w*", r"tischler|zimmerer|zimmer- und holz"),
    (r"electric\w*|elektro\w*", r"elektroinstall|elektroanlage|elektroarbeit"),
    (r"heating|ventilation|hvac|heizung\w*|lüftung\w*", r"heizung|lüftung|wärmeversorg"),
    (r"screed|estrich\w*", r"estrich"), (r"til(?:ing|es)|fliesen\w*", r"fliesen"),
    (r"furniture|möbel\w*", r"möbel"), (r"vehicles?|cars?|trucks?|fahrzeug\w*", r"fahrzeug|kraftfahr|\bpkw\b|\blkw\b"),
    (r"landscap\w*|garden\w*|gartenbau|landschaftsbau", r"landschaft|garten-"),
    (r"demolition|abbruch\w*|abriss\w*", r"abbruch"), (r"schools?|schulen?", r"schul"), (r"software", r"software|lizenzen"),
    (r"printing|druck(?:sachen|leistungen)?", r"\bdruck\b|drucksachen|druckerzeugnisse"),
    (r"sewers?|sewage|kanal(?:bau\w*|arbeiten|isation\w*)?", r"kanal"), (r"drywall|trockenbau\w*", r"trockenbau"),
    (r"steel\w*|metalwork\w*|stahlbau\w*|metallbau\w*", r"stahlbau|metallbau"), (r"plaster\w*|putzarbeiten", r"(?<!s)putzarbeit"),
    (r"masonry|bricklaying|maurer\w*", r"maurer|mauerarbeiten"), (r"earth ?works?|excavation|erdarbeiten|erdbau", r"\berd"),
    (r"solar|photovolta\w*|pv", r"photovolta|\bpv\b|solar"), (r"playgrounds?|spielpl\w*", r"spielpl"), (r"sports?|sport\w*", r"sport")]]

_STOP = set("""
    which what list show find me how many are there is do does have has having with a an the of in at on to by for from and all any that whose their its it please
    tender tenders call calls bids bid offers offer about work works contract contracts
    submission deadline deadlines date dates due close closes closing end ends ending fall falls binding period bid validity opening published publish earliest first soonest latest last
    before after until till since between located there was were been must be submitted near day
    welche welcher welches welchen wie viele wieviele zeig zeige mir liste nenne finde gibt es sind ist die der das den dem des ein eine einen einem einer mit für zu zum zur bei von vom
    im am an auf aus und alle haben hat deren dessen bitte ausschreibung ausschreibungen angebote angebot auftrag aufträge arbeiten leistungen über betreffen
    angebotsfrist abgabefrist abgabetermin einreichungsfrist bindefrist zuschlagsfrist eröffnungstermin öffnungstermin angebotsöffnung frist fristen termin datum endet enden läuft laufen ab
    veröffentlicht wurden wurde früheste frühesten zuerst späteste spätesten zuletzt als erste erstes letzte letztes vor nach bis seit zwischen eingereicht werden müssen liegt liegen region ort stadt city town
""".split())
_TOWNS = {"cologne": "köln", "munich": "münchen", "nuremberg": "nürnberg", "hanover": "hannover", "brunswick": "braunschweig"}
_NOT_A_TOWN = {"am", "an", "im", "in", "bad", "der", "groß", "klein", "nord", "süd", "sankt", "mitte", "stadt", "markt", "berg", "zentrum", "altstadt", "innenstadt", "havel", "weser", "inn", "taunus", "main"}

_FIELD = {"en": {"submission": "submission deadline", "binding": "binding period", "opening": "bid opening", "published": "publication date"},
          "de": {"submission": "Angebotsfrist", "binding": "Bindefrist", "opening": "Eröffnungstermin", "published": "Veröffentlichung"}}
MAX_LISTED = 25


def _fold(text: str) -> str:
    return unicodedata.normalize("NFC", text).lower().replace("ss", "ß")


def _day(value: str) -> Optional[date]:
    m = re.fullmatch(r"(\d\d)\.(\d\d)\.(\d{4})", value)
    try:
        return date(int(m[3]), int(m[2]), int(m[1])) if m else None
    except ValueError:
        return None


def _mention(m: re.Match, year: int) -> Optional[Tuple[date, date]]:
    """First and last day that a date in the question stands for. A month without a year means `year`, the year of the stored dates."""
    try:
        if m["year"]:
            return date(int(m["year"]), 1, 1), date(int(m["year"]), 12, 31)
        if m["name"]:
            y, month, day = int(m["ny"] or year), _MONTHS[m["name"].lower()], m["nd"] or m["ed"]
            if day:
                return (date(y, month, int(day)),) * 2
            return date(y, month, 1), date(y, month, calendar.monthrange(y, month)[1])
        return (date(int(m["iy"]), int(m["im"]), int(m["id"])) if m["iy"] else date(int(m["y"]), int(m["m"]), int(m["d"])),) * 2
    except ValueError:
        return None


def _period(text: str, year: int) -> Optional[Tuple[date, date, str]]:
    """(first day, last day, the question without its dates). None when the dates cannot be read for certain."""
    found = [m for m in _WHEN.finditer(text) if not (m[0].lower() in ("may", "mar", "march") and m[0].islower())]   # "tenders that may be ..."
    rest = text
    for m in reversed(found):
        rest = f"{rest[:m.start()]} {rest[m.end():]}"
    days = [_mention(m, year) for m in found]
    if None in days or len(days) > 2:
        return None
    if not days:
        return date.min, date.max, rest
    if len(days) == 2:
        between = text[:found[0].start()].rstrip().lower()
        if not re.search(r"\b(?:between|zwischen|from|von|vom)(?: dem| the)?$", between) or days[0][0] > days[1][1]:
            return None
        return days[0][0], days[1][1], rest
    (start, end), before = days[0], text[:found[0].start()]
    if _BEFORE.search(before):
        return date.min, date.fromordinal(start.toordinal() - 1), rest
    if _UNTIL.search(before):
        return date.min, end, rest
    if _AFTER.search(before):
        return date.fromordinal(end.toordinal() + 1), date.max, rest
    if _SINCE.search(before):
        return start, date.max, rest
    return start, end, rest


def _towns(tender: Tender) -> set:
    """The words a town can be asked by: "79098 Freiburg im Breisgau (Altstadt)" -> {"freiburg", "breisgau", "altstadt"} without the general ones."""
    return {w for w in re.findall(r"[^\W\d_]{3,}", _fold(tender["place"]))} - _NOT_A_TOWN


def _stem(word: str) -> str:
    word = re.sub(r"(?:arbeiten|leistungen)$", "", word) or word
    return re.sub(r"(?:en|er|es|e|n|s)$", "", word) if len(word) > 5 else word


def _dated(tender: Tender, field: str) -> List[Tuple[date, str]]:
    if field == "published":
        values = [tender.get("published", "")]
    else:
        stored = tender["dates"].get(field)
        values = [stored["value"], *stored["others"]] if stored else []
    return [(d, v) for v in values if (d := _day(v))]


_COUNTS_TENDERS = re.compile(r"\bhow many (?:\w+ ){0,2}tenders\b|\bwie ?viele (?:\w+ ){0,2}ausschreibungen\b", re.I)
_CANNOT = {"en": "I cannot count this: not every part of the question matches the tender table. I can count tenders by town, trade, kind (construction, services, supplies) and date.",
           "de": "Das kann ich nicht zählen: Nicht jeder Teil der Frage passt zur Ausschreibungstabelle. Zählen kann ich nach Ort, Gewerk, Art (Bau, Dienstleistung, Lieferung) und Datum."}


def across(question: str, library: Dict[str, Tender], lang: str = "en", today: Optional[date] = None) -> Optional[Dict[str, Any]]:
    """{"text", "citations", "ids"} for a question that filters, lists or counts tenders, else None: the documents have to be read.

    A count that is not understood gets an honest "cannot": a model that sees five passages would make the number up.
    """
    found = _filter(question, library, lang, today)
    if found is None and library and _COUNTS_TENDERS.search(question) and not re.search(r"\b\d{8}\b", question):
        return _reply(_CANNOT[lang])
    return found


@dataclass
class _Subject:
    """What the question asks for besides the dates."""
    kinds: List[str]
    trades: List[Tuple[str, re.Pattern]]     # (words in the question, pattern in the table)
    by_word: set                             # only these also match the issuer: "Bundesvereinigung" is no "reinigung"
    towns: List[str]
    no_town: List[str]                       # written like a place, but no tender is there

    def in_title(self, tender: Tender) -> bool:
        return all(p.search(_fold(tender["title"])) for _, p in self.trades)

    def fits(self, tender: Tender) -> bool:
        wanted = {_fold(_TOWNS.get(w.lower(), w)) for w in self.towns}
        return ((not self.kinds or tender["kind"] == self.kinds[0]) and (not wanted or bool(wanted & _towns(tender)))
                and all(p.search(_fold(f"{tender['title']} | {tender['trades']}{' | ' + tender['issuer'] if w in self.by_word else ''}"))
                        for w, p in self.trades))


@dataclass
class _Dates:
    """The dates the question asks for, and the ones that were found."""
    field: str
    start: date
    end: date
    order: str                               # "first", "last" or ""
    found: Dict[str, Tuple[date, str]] = dataclass_field(default_factory=dict)
    undated: int = 0

    @property
    def asked(self) -> bool:
        return bool(self.order) or self.start > date.min or self.end < date.max

    def choose(self, tenders: List[Tender]) -> List[Tender]:
        """The tenders with a date in the period, in order; for "first" and "last" only those on that day."""
        for t in tenders:
            stored = _dated(t, self.field)
            self.undated += not stored
            if hits := [d for d in stored if self.start <= d[0] <= self.end]:
                self.found[t["id"]] = min(hits) if self.order != "last" else max(hits)
        chosen = sorted((t for t in tenders if t["id"] in self.found), key=lambda t: self.found[t["id"]][0], reverse=self.order == "last")
        if self.order and chosen:
            chosen = [t for t in chosen if self.found[t["id"]][0] == self.found[chosen[0]["id"]][0]]
        return chosen


def _read_subject(rest: str, library: Dict[str, Tender]) -> Optional[_Subject]:
    """Kinds, trades and towns in the question. None when one word is a condition this code does not know."""
    kinds = [k for k, asked in KINDS.items() if asked.search(rest)]
    for k in kinds:
        rest = KINDS[k].sub(" ", rest)
    found = _Subject(kinds, [], set(), [], [])
    for asked, written in TRADES:
        if m := asked.search(rest):
            found.trades.append((m[0], written))
            rest = asked.sub(" ", rest)
    known = {w for t in library.values() for w in _towns(t)}
    for word in (w for w in re.findall(r"[^\W_]+", rest) if _fold(w) not in _STOP_FOLDED):
        w = _fold(_TOWNS.get(word.lower(), word))
        if w in known:
            found.towns.append(word)
        elif re.search(rf"\b(?:in|from|aus)\s+{re.escape(word)}\b", rest) and word[0].isupper():
            found.no_town.append(word)
        elif len(_stem(w)) >= 4 and any(_stem(w) in _fold(f"{t['title']} {t['trades']} {t['issuer']}") for t in library.values()):
            found.trades.append((word, re.compile(re.escape(_stem(w)))))
            found.by_word.add(word)
        else:
            return None
    return found


def _filter(question: str, library: Dict[str, Tender], lang: str, today: Optional[date]) -> Optional[Dict[str, Any]]:
    """The filtered list, or None when it is another question or one word is not understood."""
    if re.search(r'\b\d{8}\b|[„“”"«»]', question) or not (_ASKS.search(question) and _MANY.search(question)) or not library:
        return None
    text = unicodedata.normalize("NFC", question)
    fields = asked_fields(text) or (["published"] if _PUBLISHED.search(text) else [])
    if len(fields) > 1:
        return None
    field = fields[0] if fields else "submission"
    years = Counter(d.year for t in library.values() for d, _ in _dated(t, field))
    period = _period(text, years.most_common(1)[0][0] if years else date.today().year)
    if period is None:
        return None
    start, end, rest = period
    if _TODAY.search(rest):
        start, rest = max(start, today or date.today()), _TODAY.sub(" ", rest)
    order = "first" if _EARLIEST.search(rest) else "last" if _LATEST.search(rest) else ""
    dates, subject = _Dates(field, start, end, order), _read_subject(rest, library)
    if subject is None or len(subject.kinds) > 1 or (len(subject.trades) > 1 and re.search(r"\b(?:and|und)\b", question, re.I)):
        return None
    if subject.no_town:
        what = f"„{' '.join(subject.no_town)}“" if lang == "de" else f"“{' '.join(subject.no_town)}”"
        return _reply(f"Keine der {len(library)} Ausschreibungen nennt {what} als Ort. Gesucht wird nach Städten und Gemeinden, nicht nach Bundesländern."
                      if lang == "de" else f"None of the {len(library)} tenders names {what} as its place. You can filter by town, not by federal state.")
    chosen = [t for t in library.values() if subject.fits(t)]
    chosen = dates.choose(chosen) if dates.asked else sorted(chosen, key=lambda t: not subject.in_title(t))
    return _write(chosen, dates, subject, bool(_COUNT.search(question)), lang)


_STOP_FOLDED = {_fold(w) for w in _STOP}


def _reply(text: str, citations: Optional[List[Dict[str, Any]]] = None, ids: Optional[List[str]] = None) -> Dict[str, Any]:
    return {"text": text, "citations": citations or [], "ids": ids or []}


def _conditions(dates: _Dates, subject: _Subject, de: bool) -> List[str]:
    """Every condition that was used, in words."""
    show = lambda d: d.strftime("%d.%m.%Y")  # noqa: E731
    used = []
    if subject.kinds:
        used.append({"construction": "Bauauftrag", "services": "Dienstleistung", "supplies": "Lieferauftrag"}[subject.kinds[0]] if de else subject.kinds[0])
    if subject.towns:
        used.append(("Ort " if de else "place ") + (" oder " if de else " or ").join(subject.towns))
    used += [(f"{'Titel, Kategorie oder Vergabestelle' if w in subject.by_word else 'Titel oder Kategorie'} passt zu „{w}“" if de
              else f"{'title, category or issuer' if w in subject.by_word else 'title or category'} matches “{w}”") for w, _ in subject.trades]
    name = _FIELD["de" if de else "en"][dates.field]
    if dates.order:
        used.append({"first": "früheste ", "last": "späteste "}[dates.order] + name if de else {"first": "earliest ", "last": "latest "}[dates.order] + name)
    if dates.start > date.min and dates.end < date.max:
        used.append(f"{name} {show(dates.start)} {'bis' if de else 'to'} {show(dates.end)}")
    elif dates.start > date.min:
        used.append(f"{name} {'ab' if de else 'from'} {show(dates.start)}")
    elif dates.end < date.max:
        used.append(f"{name} {'bis' if de else 'up to'} {show(dates.end)}")
    return used


def _line(t: Tender, dates: _Dates, subject: _Subject, de: bool) -> Tuple[str, Optional[Dict[str, Any]]]:
    """One tender of the list, and the citation of its date when the date was read from a document."""
    line, citation = f"• {t['id']}: {t['title']}, {t['place']}", None
    if t["id"] in dates.found:
        value, stored = dates.found[t["id"]][1], t["dates"].get(dates.field)
        line += f", {value}"
        if stored and stored["value"] == value:
            label = f"{stored['rel_path'].rsplit('/', 1)[-1]}:p{stored['page_start']}"
            line += f" [{label}]"
            citation = {"label": label, "quote": stored["quote"], "quoted_by_model": False, "tender_id": t["id"], "rel_path": stored["rel_path"],
                        "collection": t.get("collection"), "page_start": stored["page_start"], "page_end": stored["page_end"]}
    elif subject.trades and not subject.in_title(t):
        line += " (nicht im Titel)" if de else " (not in the title)"
    return line, citation


def _write(chosen: List[Tender], dates: _Dates, subject: _Subject, count: bool, lang: str) -> Dict[str, Any]:
    """The answer says every condition that was used, so the reader can see how the question was understood."""
    de, n, undated = lang == "de", len(chosen), dates.undated
    used = _conditions(dates, subject, de)
    head = (f"{n if n else 'Keine'} Ausschreibung{'' if n == 1 else 'en'}" if de else f"{n if n else 'No'} tender{'' if n == 1 else 's'}") + (f" ({'; '.join(used)})" if used else "")
    listed = [_line(t, dates, subject, de) for t in chosen[:MAX_LISTED]] if used or not count else []     # "how many tenders are there?" needs the number only
    lines = [head + (":" if n and (used or not count) else "."), *(line for line, _ in listed)]
    if len(lines) > 1 and n > MAX_LISTED:
        lines.append(f"… und {n - MAX_LISTED} weitere." if de else f"… and {n - MAX_LISTED} more.")
    if undated:
        name = _FIELD[lang][dates.field]
        lines.append(f"Achtung: Bei {undated} weiteren passenden Ausschreibungen ist kein Datum gespeichert ({name}), sie können hier fehlen." if de
                     else f"Note: {undated} more matching tender{'' if undated == 1 else 's'} {'has' if undated == 1 else 'have'} no stored date ({name}) and may be missing here.")
    return _reply("\n".join(lines), [c for _, c in listed if c], [t["id"] for t in chosen])
