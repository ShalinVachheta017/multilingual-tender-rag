"""Read the key dates of every tender from the prepared chunks (no OCR, no GPU, a few seconds).

    python scripts/data_processing/extract_facts.py

Run it after prepare_chunks.py. It writes data/state/facts_<collection>.json; see src/core/facts.py.
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from src.core.config import CFG
from src.core.facts import FIELDS, by_support, extract, facts_path
from src.core.io import clean_text
from src.core.prepare import read_records


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--chunks-file", default=str(CFG.chunks_path))
    p.add_argument("--collection", default=CFG.qdrant_collection)
    args = p.parse_args()

    store, tenders = defaultdict(list), set()
    for record in read_records(Path(args.chunks_file)):
        tenders.add(record["tender_id"])
        for chunk in record["chunks"]:
            chunk["text"] = clean_text(chunk["text"])
        store[record["tender_id"]] += extract(record)
    out = facts_path(args.collection)
    out.write_text(json.dumps(store, ensure_ascii=False, indent=1), encoding="utf-8")
    for field in FIELDS:
        print_field(field, store, len(tenders))
    print(f"written: {out}")


def print_field(field: str, store: dict, tender_count: int) -> None:
    """How many tenders have this date, and in how many the documents give different dates."""
    found, disagree = 0, 0
    for facts in store.values():
        of_this_field = []
        for fact in facts:
            if fact["field"] == field:
                of_this_field.append(fact)
        values = by_support(of_this_field)
        if values:
            found += 1
        if len(values) > 1:
            disagree += 1
    print(f"{field:11} found in {found:3} of {tender_count} tenders, documents disagree in {disagree}")


if __name__ == "__main__":
    main()
