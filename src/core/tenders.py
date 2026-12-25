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
    name = issuer_name(entry) or re.split(r"\n|\d|www\.|\S+@", entry, maxsplit=1)[0]
    name = name.strip(" ;,:-(\"")
    return (name if len(name) > 3 else " ".join(entry.split()))[:120]


def _dates(facts: List[Dict[str, Any]]) -> Dict[str, Any]:
    """field -> the date most documents give, where it stands, and any other date the documents give for it."""
    out = {}
    for field in FIELDS:
        found = by_support([f for f in facts if f["field"] == field])
        if found:
            first = found[0]
            out[field] = {k: first[k] for k in ("value", "quote", "rel_path", "page_start", "page_end")} | {"others": [f["value"] for f in found[1:]]}
    return out


@lru_cache(maxsize=2)
def _all(_version: tuple) -> Dict[str, Dict[str, Any]]:
    joiner = ExcelMetadataJoiner(CFG.metadata_path)
    joiner._load_once()
    facts, out = load(CFG.qdrant_collection), {}
    for tid, row in joiner._map.items():
        if not (CFG.extract_dir / tid).is_dir():        # in the table, but its documents were never delivered
            continue
        kind = str(row.get("auftragsart") or "")
        out[tid] = {"id": tid, "title": str(row.get("titel") or tid).strip(), "issuer": _issuer(str(row.get("vergabestelle_komplett") or "")),
                    "place": str(row.get("region") or "").strip(), "procedure": str(row.get("verfahrensart") or "").strip(),
                    "kind": next((v for k, v in KINDS.items() if kind.startswith(k)), "other"),
                    "published": str(row.get("datum") or "").strip(), "trades": str(row.get("kategorien") or "").strip(),
                    "dates": _dates(facts.get(tid, []))}
    return out


def tenders() -> Dict[str, Dict[str, Any]]:
    """Tender id -> its entry; read again when the metadata table or the facts file changes."""
    return _all((CFG.metadata_path.stat().st_mtime if CFG.metadata_path.exists() else 0, facts_version(CFG.qdrant_collection), str(CFG.extract_dir)))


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
    return {**entry, "collection": CFG.qdrant_collection, "files": sorted(files, key=lambda f: f["name"].lower())}
