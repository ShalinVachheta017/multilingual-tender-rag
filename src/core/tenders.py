"""The tender list for the web app: what each tender is about, who issues it, its key dates and its files.

Everything comes from what indexing already stored: the metadata table, the key facts (facts.py) and the tender folders.
E-mail addresses and phone numbers in the table are never passed on.
"""
from __future__ import annotations

import os
import re
from functools import lru_cache
from typing import Any, Dict, List, Optional

from .config import CFG
from .facts import FIELDS, by_support, facts_version, issuer_name, load
from .io import ExcelMetadataJoiner

KINDS = {"Bau": "construction", "Dienst": "services", "Liefer": "supplies"}
SHOWN = {".pdf", ".docx", ".doc", ".xlsx", ".xlsm", ".xls", ".x83", ".txt", ".jpg", ".jpeg", ".png"}


def _issuer(entry: str) -> str:
    """The name to show. When name and address cannot be told apart, the entry up to its first number or web address."""
    name = issuer_name(entry)
    if not name:
        name = re.split(r"\n|\d|www\.|\S+@", entry, maxsplit=1)[0]
    name = name.strip(" ;,:-(\"")
    if len(name) <= 3:
        name = " ".join(entry.split())
    return name[:120]


def _dates(facts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """field -> the date most documents give, where it stands, and any other date the documents give for it."""
    result = {}
    for field in FIELDS:
        of_this_field = []
        for fact in facts:
            if fact["field"] == field:
                of_this_field.append(fact)
        found = by_support(of_this_field)
        if not found:
            continue
        first = found[0]
        entry = {}
        for key in ("value", "quote", "rel_path", "page_start", "page_end"):
            entry[key] = first[key]
        entry["others"] = []
        for other in found[1:]:
            entry["others"].append(other["value"])
        result[field] = entry
    return result


@lru_cache(maxsize=2)
def _all(_version: tuple) -> Dict[str, Dict[str, Any]]:
    """Every tender of the library. `_version` only makes the cache reload when a file changed."""
    joiner = ExcelMetadataJoiner(CFG.metadata_path)
    joiner._load_once()
    facts = load(CFG.qdrant_collection)
    result = {}
    for tender_id, row in joiner._map.items():
        if not (CFG.extract_dir / tender_id).is_dir():        # in the table, but its documents were never delivered
            continue
        written_kind = str(row.get("auftragsart") or "")
        kind = "other"
        for start_of_word, name in KINDS.items():
            if written_kind.startswith(start_of_word):
                kind = name
                break
        result[tender_id] = {
            "id": tender_id,
            "title": str(row.get("titel") or tender_id).strip(),
            "issuer": _issuer(str(row.get("vergabestelle_komplett") or "")),
            "place": str(row.get("region") or "").strip(),
            "procedure": str(row.get("verfahrensart") or "").strip(),
            "kind": kind,
            "published": str(row.get("datum") or "").strip(),
            "trades": str(row.get("kategorien") or "").strip(),
            "dates": _dates(facts.get(tender_id, [])),
            "collection": CFG.qdrant_collection,        # a citation needs it to open the page
        }
    return result


def tenders() -> Dict[str, Dict[str, Any]]:
    """Tender id -> its entry; read again when the metadata table or the facts file changes."""
    table_changed = 0
    if CFG.metadata_path.exists():
        table_changed = CFG.metadata_path.stat().st_mtime
    return _all((table_changed, facts_version(CFG.qdrant_collection), str(CFG.extract_dir)))


def tender(tender_id: str) -> Optional[Dict[str, Any]]:
    """One entry with its files, or None. Only ids from the table are looked up, so the id can never be a path."""
    entry = tenders().get(tender_id)
    if entry is None:
        return None
    files = []
    for folder, _, names in os.walk(CFG.extract_dir / tender_id):
        for name in names:
            if os.path.splitext(name)[1].lower() in SHOWN:
                path = os.path.relpath(os.path.join(folder, name), CFG.extract_dir).replace("\\", "/")
                files.append({"name": name, "rel_path": path})

    def lower_name(file):
        return file["name"].lower()

    files.sort(key=lower_name)
    return {**entry, "collection": CFG.qdrant_collection, "files": files}
