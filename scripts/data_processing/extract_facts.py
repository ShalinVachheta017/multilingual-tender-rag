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
        values = [by_support([f for f in facts if f["field"] == field]) for facts in store.values()]
        print(f"{field:11} found in {sum(map(bool, values)):3} of {len(tenders)} tenders, "
              f"documents disagree in {sum(len(v) > 1 for v in values)}")
    print(f"written: {out}")


if __name__ == "__main__":
    main()
