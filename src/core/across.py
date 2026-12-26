r"""Questions about the whole tender library, answered by code: filters, counts, first and last deadline.

    across("Which tenders in Leipzig have a submission deadline in April 2023?", tenders())

Search finds the best few passages, so it can never count or say "none". This reads the tender table and the stored dates instead.
Strict on purpose: every word of the question must be understood (a town, a kind, a trade, a date, a word from a title), else
the result is None and the question takes the normal way. A filter that was ignored would give a wrong list that looks right.

HOW TO READ THIS FILE: it turns one sentence into a filter, runs the filter, writes the result.

    "How many roofing tenders are there in Leipzig in April?"
      how many   -> the reader wants a count                     (_COUNT)
      tenders    -> about many tenders, so this file answers     (_ASKS and _MANY)
      April      -> submission deadline from 1 to 30 April       (_period)
      roofing    -> title or category contains "dachdeck..."     (TRADE_WORDS)
      Leipzig    -> the tender's place                           (_towns)

Read in this order: across() -> _filter() (six numbered steps) -> _read_subject() -> _Subject.fits() -> _write().
The long patterns at the top are only word lists. You do not need them to follow the logic.

A few terms used in the patterns:  \b = edge of a word,  \w* = any more letters,  (?:a|b) = a or b,
(?P<d>...) = remember this part under the name "d".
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

# PART 1: WORD LISTS. What kind of question is it?
# _ASKS: it asks for a list or a number ("which", "how many", "zeige").
# _MANY: it is about tenders in general ("tenders", "Ausschreibungen"). Both must match.
_ASKS = re.compile(r"\b(?:which|what|list|show|find|how many|are there|is there|welche\w*|wie ?viele|zeig\w*|liste|nenne|gibt es|finde)\b", re.I)
_MANY = re.compile(r"\b(?:tenders|calls for (?:bids|tenders)|ausschreibungen)\b|\b(?:which|welche) (?:tender|ausschreibung)\b", re.I)
# _COUNT: "how many". _EARLIEST / _LATEST: "the first deadline", "the last one".
_COUNT = re.compile(r"\bhow many\b|\bwie ?viele\b", re.I)
_EARLIEST = re.compile(r"\b(?:earliest|first|soonest|früheste\w*|zuerst|als erste\w*)\b", re.I)
_LATEST = re.compile(r"\b(?:latest|last|späteste\w*|zuletzt|als letzte\w*)\b", re.I)
# _PUBLISHED: the publication date is meant. _TODAY: only deadlines from today on ("still open").
_PUBLISHED = re.compile(r"\b(?:published|veröffentlicht\w*)\b", re.I)
_TODAY = re.compile(r"\b(?:still open|currently open|open now|noch offen\w*|aktuell offen\w*)\b", re.I)

# PART 2: DATES IN A QUESTION.
# _MONTHS maps every spelling to its number: "march", "märz" and "mär" are all 3.
_MONTHS = {}
for number, names in enumerate(["january januar jan", "february februar feb", "march märz mär", "april apr", "may mai", "june juni jun",
                                "july juli jul", "august aug", "september sep", "october oktober oct okt", "november nov",
                                "december dezember dec dez"], 1):
    for name in names.split():
        _MONTHS[name] = number
_MONTH = "|".join(sorted(_MONTHS, key=len, reverse=True))
# _WHEN finds one date written in any of these ways (the names in <> say which part is which):
#     18.04.2023        -> d, m, y
#     2023-04-18        -> iy, im, id
#     3 April 2023      -> nd, name, ny
#     April 3, 2023     -> name, ed, ny
#     April             -> name
#     2023              -> year
_WHEN = re.compile(rf"\b(?P<d>\d{{1,2}})\.\s?(?P<m>\d{{1,2}})\.\s?(?P<y>\d{{4}})\b|\b(?P<iy>\d{{4}})-(?P<im>\d\d)-(?P<id>\d\d)\b"
                   rf"|(?:\b(?P<nd>\d{{1,2}})(?:\.|st|nd|rd|th)?\s+)?\b(?P<name>{_MONTH})\b\.?(?:\s+(?P<ed>\d{{1,2}})(?:st|nd|rd|th)?\b(?=,|\s+\d{{4}}))?(?:,?\s+(?P<ny>\d{{4}}))?\b"
                   r"|\b(?P<year>20\d\d)\b", re.I)
# The word just before a date says which side of it is meant:
# "before 3 May", "until 3 May" (includes the day), "after 3 May", "from 3 May" (includes the day).
_BEFORE = re.compile(r"\b(?:before|vor)(?: dem| the)?\s*$", re.I)
_UNTIL = re.compile(r"\b(?:until|till|by|bis)(?: zum| the)?\s*$", re.I)
_AFTER = re.compile(r"\b(?:after|nach)(?: dem| the)?\s*$", re.I)
_SINCE = re.compile(r"\b(?:from|since|ab|seit)(?: dem| the)?\s*$", re.I)

# PART 3: WHAT THE READER CAN ASK FOR.
def _fold(text: str) -> str:
    """Lower case, ß as ss: "Strasse" and "Straße" are one word. Not ss to ß: that cut "Kreisstraße" into "Kreißtraße"."""
    return unicodedata.normalize("NFC", text).lower().replace("ß", "ss")


KINDS = {"construction": re.compile(r"\b(?:construction(?: works?)?|works contracts?|bauaufträge\w*|bauleistung\w*|bauausschreibung\w*)\b", re.I),
         "services": re.compile(r"\b(?:services?(?: contracts?)?|dienstleistung\w*)\b", re.I),
         "supplies": re.compile(r"\b(?:suppl(?:y|ies)(?: contracts?)?|lieferauftr\w*|lieferaufträge\w*|lieferleistung\w*|lieferungen)\b", re.I)}

# How a trade is asked for (German or English) -> how the title or the category of the table writes it.
# ponytail: a hand-written list; a trade that is missing here is still found when its German word stands in a title or category
TRADE_WORDS = [
    (r"roof\w*|dach(?:decker|deck|bau|abdichtungs)?-?(?:arbeiten|sanierung\w*)?", r"dachdeck|dacherdeck|dachabdicht"),
    (r"paint\w*|maler\w*|anstrich\w*", r"maler|anstrich|lackier"),
    (r"scaffold\w*|gerüst\w*", r"gerüst"),
    (r"roads?|road ?(?:works?|building|construction|repairs?)?|street works?|straßen(?:bau\w*|arbeiten|sanierung)?", r"straßen(?:bau|erneuer)|bundesstraße|straße\b"),
    (r"cleaning|reinigung\w*|gebäudereinigung", r"(?<!ve)reinigung(?!sarbeiten)"),
    (r"carpent\w*|joinery|tischler\w*|schreiner\w*|zimmerer\w*", r"tischler|zimmerer|zimmer- und holz"),
    (r"electric\w*|elektro\w*", r"elektroinstall|elektroanlage|elektroarbeit"),
    (r"heating|ventilation|hvac|heizung\w*|lüftung\w*", r"heizung|lüftung|wärmeversorg"),
    (r"screed|estrich\w*", r"estrich"),
    (r"til(?:ing|es)|fliesen\w*", r"fliesen"),
    (r"furniture|möbel\w*", r"möbel"),
    (r"vehicles?|cars?|trucks?|fahrzeug\w*", r"fahrzeug|kraftfahr|\bpkw\b|\blkw\b"),
    (r"landscap\w*|garden\w*|gartenbau|landschaftsbau", r"landschaft|garten-"),
    (r"demolition|abbruch\w*|abriss\w*", r"abbruch"),
    (r"schools?|schulen?", r"schul"),
    (r"software", r"software|lizenzen"),
    (r"printing|druck(?:sachen|leistungen)?", r"\bdruck\b|drucksachen|druckerzeugnisse"),
    (r"sewers?|sewage|kanal(?:bau\w*|arbeiten|isation\w*)?", r"kanal"),
    (r"drywall|trockenbau\w*", r"trockenbau"),
    (r"steel\w*|metalwork\w*|stahlbau\w*|metallbau\w*", r"stahlbau|metallbau"),
    (r"plaster\w*|putzarbeiten", r"(?<!s)putzarbeit"),
    (r"masonry|bricklaying|maurer\w*", r"maurer|mauerarbeiten"),
    (r"earth ?works?|excavation|erdarbeiten|erdbau", r"\berd"),
    (r"solar|photovolta\w*|pv", r"photovolta|\bpv\b|solar"),
    (r"playgrounds?|spielpl\w*", r"spielpl"),
    (r"sports?|sport\w*", r"sport"),
]
TRADES = []
for asked_words, written_words in TRADE_WORDS:
    TRADES.append((re.compile(rf"\b(?:{asked_words})\b", re.I), re.compile(_fold(written_words), re.I)))

# _STOP: words that carry no condition. Every OTHER word of a question must be understood,
# or this file gives no answer (see _read_subject).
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
# _TOWNS: English town names -> German ones.
# _NOT_A_TOWN: parts of place names that are too general to identify a town ("Bad", "am", "Nord").
_TOWNS = {"cologne": "köln", "munich": "münchen", "nuremberg": "nürnberg", "hanover": "hannover", "brunswick": "braunschweig"}
_NOT_A_TOWN = {"am", "an", "im", "in", "bad", "der", "groß", "klein", "nord", "süd", "sankt", "mitte", "stadt", "markt", "berg", "zentrum", "altstadt", "innenstadt", "havel", "weser", "inn", "taunus", "main"}

# _FIELD: how each date is named in the answer. MAX_LISTED: longer lists are cut.
_FIELD = {"en": {"submission": "submission deadline", "binding": "binding period", "opening": "bid opening", "published": "publication date"},
          "de": {"submission": "Angebotsfrist", "binding": "Bindefrist", "opening": "Eröffnungstermin", "published": "Veröffentlichung"}}
MAX_LISTED = 25


def _day(value: str) -> Optional[date]:
    """"03.06.2023" as a date, or None."""
    match = re.fullmatch(r"(\d\d)\.(\d\d)\.(\d{4})", value)
    if not match:
        return None
    try:
        return date(int(match[3]), int(match[2]), int(match[1]))
    except ValueError:
        return None


# PART 4: HELPERS FOR DATES AND WORDS.
def _mention(m: re.Match, year: int) -> Optional[Tuple[date, date]]:
    """First and last day that a date in the question stands for. A month without a year means `year`, the year of the stored dates."""
    try:
        if m["year"]:                                    # only a year: "2023"
            return date(int(m["year"]), 1, 1), date(int(m["year"]), 12, 31)
        if m["name"]:                                    # a month name: "April", "3 April 2023"
            stated_year = int(m["ny"] or year)
            month = _MONTHS[m["name"].lower()]
            day = m["nd"] or m["ed"]
            if day:
                one_day = date(stated_year, month, int(day))
                return one_day, one_day
            last_day = calendar.monthrange(stated_year, month)[1]
            return date(stated_year, month, 1), date(stated_year, month, last_day)
        if m["iy"]:                                      # 2023-04-18
            one_day = date(int(m["iy"]), int(m["im"]), int(m["id"]))
        else:                                            # 18.04.2023
            one_day = date(int(m["y"]), int(m["m"]), int(m["d"]))
        return one_day, one_day
    except ValueError:
        return None


# Example: "tenders closing before May" with year 2023
#     -> (the earliest possible day, 30.04.2023, "tenders closing before  ")
def _period(text: str, year: int) -> Optional[Tuple[date, date, str]]:
    """(first day, last day, the question without its dates). None when the dates cannot be read for certain."""
    found = []
    for m in _WHEN.finditer(text):
        # "tenders that may be ..." is not the month May
        if m[0].lower() in ("may", "mar", "march") and m[0].islower():
            continue
        found.append(m)

    rest = text
    for m in reversed(found):                            # from the back, so the positions stay right
        rest = f"{rest[:m.start()]} {rest[m.end():]}"

    days = []
    for m in found:
        days.append(_mention(m, year))
    if None in days or len(days) > 2:
        return None
    if not days:
        return date.min, date.max, rest

    before = text[:found[0].start()]
    if len(days) == 2:                                   # "between 1 April and 30 May"
        words_before = before.rstrip().lower()
        is_range = re.search(r"\b(?:between|zwischen|from|von|vom)(?: dem| the)?$", words_before)
        if not is_range or days[0][0] > days[1][1]:
            return None
        return days[0][0], days[1][1], rest

    start, end = days[0]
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
    """The words a town can be asked by: "79098 Freiburg im Breisgau (Altstadt)" -> {"freiburg", "breisgau"} without the general ones."""
    words = set(re.findall(r"[^\W\d_]{3,}", _fold(tender["place"])))
    return words - {_fold(word) for word in _NOT_A_TOWN}


# Cuts the ending so that forms of a word match: "Fenstern" -> "Fenster", found in "Fensterbau".
def _stem(word: str) -> str:
    word = re.sub(r"(?:arbeiten|leistungen)$", "", word) or word
    return re.sub(r"(?:en|er|es|e|n|s)$", "", word) if len(word) > 5 else word


def _dated(tender: Tender, field: str) -> List[Tuple[date, str]]:
    """Every stored date of one field, as (date, the text as written)."""
    if field == "published":
        values = [tender.get("published", "")]
    else:
        stored = tender["dates"].get(field)
        if stored:
            values = [stored["value"]] + list(stored["others"])
        else:
            values = []
    result = []
    for value in values:
        day = _day(value)
        if day:
            result.append((day, value))
    return result


_COUNTS_TENDERS = re.compile(r"\bhow many (?:\w+ ){0,2}tenders\b|\bwie ?viele (?:\w+ ){0,2}ausschreibungen\b", re.I)
_CANNOT = {"en": "I cannot count this: not every part of the question matches the tender table. I can count tenders by town, trade, kind (construction, services, supplies) and date.",
           "de": "Das kann ich nicht zählen: Nicht jeder Teil der Frage passt zur Ausschreibungstabelle. Zählen kann ich nach Ort, Gewerk, Art (Bau, Dienstleistung, Lieferung) und Datum."}


# PART 5: THE ENTRY POINT. Everything outside this file calls only this function.
def across(question: str, library: Dict[str, Tender], lang: str = "en", today: Optional[date] = None) -> Optional[Dict[str, Any]]:
    """{"text", "citations", "ids"} for a question that filters, lists or counts tenders, else None: the documents have to be read.

    A count that is not understood gets an honest "cannot": a model that sees five passages would make the number up.
    """
    found = _filter(question, library, lang, today)
    if found is None and library and _COUNTS_TENDERS.search(question) and not re.search(r"\b\d{8}\b", question):
        return _reply(_CANNOT[lang])
    return found


# PART 6: TWO SMALL RECORDS. _Subject = which tenders (kind, trade, town). _Dates = which period.
@dataclass
class _Subject:
    """What the question asks for besides the dates."""
    kinds: List[str]
    trades: List[Tuple[str, re.Pattern]]     # (words in the question, pattern in the table)
    by_word: set                             # only these also match the issuer: "Bundesvereinigung" is no "reinigung"
    towns: List[str]
    no_town: List[str]                       # written like a place, but no tender is there

    def in_title(self, tender: Tender) -> bool:
        """True when every asked trade stands in the title."""
        title = _fold(tender["title"])
        for word, pattern in self.trades:
            if not pattern.search(title):
                return False
        return True

    def fits(self, tender: Tender) -> bool:
        """True when the tender matches the kind, the town and every trade."""
        if self.kinds and tender["kind"] != self.kinds[0]:
            return False
        wanted = set()
        for town in self.towns:
            wanted.add(_fold(_TOWNS.get(town.lower(), town)))
        if wanted and not (wanted & _towns(tender)):         # none of the asked towns
            return False
        for word, pattern in self.trades:
            text = f"{tender['title']} | {tender['trades']}"
            if word in self.by_word:
                text += f" | {tender['issuer']}"
            if not pattern.search(_fold(text)):
                return False
        return True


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
        newest_first = self.order == "last"
        for tender in tenders:
            stored = _dated(tender, self.field)
            if not stored:
                self.undated += 1
            in_period = []
            for entry in stored:
                if self.start <= entry[0] <= self.end:
                    in_period.append(entry)
            if in_period:
                if newest_first:
                    self.found[tender["id"]] = max(in_period)
                else:
                    self.found[tender["id"]] = min(in_period)

        def found_date(tender):
            return self.found[tender["id"]][0]

        chosen = []
        for tender in tenders:
            if tender["id"] in self.found:
                chosen.append(tender)
        chosen.sort(key=found_date, reverse=newest_first)
        if not self.order or not chosen:
            return chosen
        same_day = []                                        # "first" and "last": only the tenders of that day
        for tender in chosen:
            if found_date(tender) == found_date(chosen[0]):
                same_day.append(tender)
        return same_day


# PART 7: UNDERSTAND THE WORDS. Each recognised word is removed from the sentence or filed;
# one unknown word ends it with None. A half-understood filter would give a wrong list.
def _read_subject(rest: str, library: Dict[str, Tender]) -> Optional[_Subject]:
    """Kinds, trades and towns in the question. None when one word is a condition this code does not know."""
    kinds = []
    for kind, pattern in KINDS.items():
        if pattern.search(rest):
            kinds.append(kind)
    for kind in kinds:
        rest = KINDS[kind].sub(" ", rest)

    found = _Subject(kinds, [], set(), [], [])
    for asked, written in TRADES:
        match = asked.search(rest)
        if match:
            found.trades.append((match[0], written))
            rest = asked.sub(" ", rest)

    known_towns = set()
    for tender in library.values():
        known_towns |= _towns(tender)

    # Every word that is left must be explained: a town, or a word from a title, category or issuer.
    words = []
    for word in re.findall(r"[^\W_]+", rest):
        if _fold(word) not in _STOP_FOLDED:
            words.append(word)
    for word in words:
        folded = _fold(_TOWNS.get(word.lower(), word))
        if folded in known_towns:
            found.towns.append(word)
        elif re.search(rf"\b(?:in|from|aus)\s+{re.escape(word)}\b", rest) and word[0].isupper():
            found.no_town.append(word)                   # written like a place, but no tender is there
        elif len(_stem(folded)) >= 4 and _in_library(_stem(folded), library):
            found.trades.append((word, re.compile(re.escape(_stem(folded)))))
            found.by_word.add(word)
        else:
            return None
    return found


def _in_library(stem: str, library: Dict[str, Tender]) -> bool:
    """True when the word stands in a title, category or issuer of some tender."""
    for tender in library.values():
        if stem in _fold(f"{tender['title']} {tender['trades']} {tender['issuer']}"):
            return True
    return False


# PART 8: THE SIX STEPS.
def _filter(question: str, library: Dict[str, Tender], lang: str, today: Optional[date]) -> Optional[Dict[str, Any]]:
    """The filtered list, or None when it is another question or one word is not understood."""
    # 1. Is it a question about many tenders? A tender number or a quoted title means one tender.
    if re.search(r'\b\d{8}\b|[„“”"«»]', question):
        return None
    if not (_ASKS.search(question) and _MANY.search(question)) or not library:
        return None
    text = unicodedata.normalize("NFC", question)

    # 2. Which date is meant? The submission deadline unless the question says otherwise.
    fields = asked_fields(text)
    if not fields and _PUBLISHED.search(text):
        fields = ["published"]
    if len(fields) > 1:
        return None
    if fields:
        field = fields[0]
    else:
        field = "submission"

    # 3. Which period? A month without a year means the most common year of the stored dates.
    years = Counter()
    for tender in library.values():
        for day, written in _dated(tender, field):
            years[day.year] += 1
    if years:
        usual_year = years.most_common(1)[0][0]
    else:
        usual_year = date.today().year
    period = _period(text, usual_year)
    if period is None:
        return None
    start, end, rest = period
    if _TODAY.search(rest):                              # "still open"
        start = max(start, today or date.today())
        rest = _TODAY.sub(" ", rest)

    # 4. First or last?
    if _EARLIEST.search(rest):
        order = "first"
    elif _LATEST.search(rest):
        order = "last"
    else:
        order = ""

    # 5. Kind, trade, town.
    dates = _Dates(field, start, end, order)
    subject = _read_subject(rest, library)
    if subject is None or len(subject.kinds) > 1:
        return None
    if len(subject.trades) > 1 and re.search(r"\b(?:and|und)\b", question, re.I):
        return None
    if subject.no_town:
        if lang == "de":
            what = f"„{' '.join(subject.no_town)}“"
            return _reply(f"Keine der {len(library)} Ausschreibungen nennt {what} als Ort. Gesucht wird nach Städten und Gemeinden, nicht nach Bundesländern.")
        what = f"“{' '.join(subject.no_town)}”"
        return _reply(f"None of the {len(library)} tenders names {what} as its place. You can filter by town, not by federal state.")

    # 6. Filter, sort and write the answer.
    chosen = []
    for tender in library.values():
        if subject.fits(tender):
            chosen.append(tender)
    if dates.asked:
        chosen = dates.choose(chosen)
    else:
        def not_in_title(tender):                        # tenders with the word in the title come first
            return not subject.in_title(tender)
        chosen = sorted(chosen, key=not_in_title)
    return _write(chosen, dates, subject, bool(_COUNT.search(question)), lang)


_STOP_FOLDED = set()
for word in _STOP:
    _STOP_FOLDED.add(_fold(word))


# PART 9: WRITE THE ANSWER in the reader's language, naming every condition that was used.
def _reply(text: str, citations: Optional[List[Dict[str, Any]]] = None, ids: Optional[List[str]] = None) -> Dict[str, Any]:
    return {"text": text, "citations": citations or [], "ids": ids or []}


def _conditions(dates: _Dates, subject: _Subject, de: bool) -> List[str]:
    """Every condition that was used, in words."""
    def show(day):
        return day.strftime("%d.%m.%Y")

    used = []
    if subject.kinds:
        if de:
            used.append({"construction": "Bauauftrag", "services": "Dienstleistung", "supplies": "Lieferauftrag"}[subject.kinds[0]])
        else:
            used.append(subject.kinds[0])
    if subject.towns:
        if de:
            used.append("Ort " + " oder ".join(subject.towns))
        else:
            used.append("place " + " or ".join(subject.towns))

    for word, pattern in subject.trades:
        with_issuer = word in subject.by_word
        if de:
            where = "Titel, Kategorie oder Vergabestelle" if with_issuer else "Titel oder Kategorie"
            used.append(f"{where} passt zu „{word}“")
        else:
            where = "title, category or issuer" if with_issuer else "title or category"
            used.append(f"{where} matches “{word}”")

    name = _FIELD["de" if de else "en"][dates.field]
    if dates.order:
        if de:
            used.append({"first": "früheste ", "last": "späteste "}[dates.order] + name)
        else:
            used.append({"first": "earliest ", "last": "latest "}[dates.order] + name)

    has_start = dates.start > date.min
    has_end = dates.end < date.max
    if has_start and has_end:
        used.append(f"{name} {show(dates.start)} {'bis' if de else 'to'} {show(dates.end)}")
    elif has_start:
        used.append(f"{name} {'ab' if de else 'from'} {show(dates.start)}")
    elif has_end:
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
    de = lang == "de"
    total = len(chosen)
    undated = dates.undated
    used = _conditions(dates, subject, de)

    # The first line: "3 tenders (place Leipzig)".
    if de:
        head = f"{total if total else 'Keine'} Ausschreibung{'' if total == 1 else 'en'}"
    else:
        head = f"{total if total else 'No'} tender{'' if total == 1 else 's'}"
    if used:
        head += f" ({'; '.join(used)})"

    # "How many tenders are there?" needs the number only.
    show_list = bool(used) or not count
    head += ":" if total and show_list else "."

    lines = [head]
    citations = []
    if show_list:
        for tender in chosen[:MAX_LISTED]:
            line, citation = _line(tender, dates, subject, de)
            lines.append(line)
            if citation:
                citations.append(citation)
    if len(lines) > 1 and total > MAX_LISTED:
        more = total - MAX_LISTED
        lines.append(f"… und {more} weitere." if de else f"… and {more} more.")

    if undated:
        name = _FIELD[lang][dates.field]
        if de:
            lines.append(f"Achtung: Bei {undated} weiteren passenden Ausschreibungen ist kein Datum gespeichert ({name}), sie können hier fehlen.")
        else:
            plural = "" if undated == 1 else "s"
            verb = "has" if undated == 1 else "have"
            lines.append(f"Note: {undated} more matching tender{plural} {verb} no stored date ({name}) and may be missing here.")

    ids = []
    for tender in chosen:
        ids.append(tender["id"])
    return _reply("\n".join(lines), citations, ids)
