"""Write a readable checklist for checking the questions by hand, then record your decisions.

    python evaluation/make_checklist.py --split dev          # writes evaluation/verify_dev.md (open it in VS Code)
    python evaluation/verify_questions.py --split dev        # records y / c / d for each pair

For every question pair the checklist shows: both questions and the expected answers, what to look at
(the PDF with its full path and page, the tender's row in the metadata Excel, or what to search for when the
question is meant to be unanswerable) and the text the index holds for that page, so you can compare quickly.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import pandas as pd
from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels

from src.core.config import CFG

HERE = Path(__file__).parent
SHOW = ["titel", "datum", "region", "verfahrensart", "vergabestelle_komplett", "name_der_vergabestelle"]


def page_text(client, tender: str, name: str, page: int, quote: str) -> str:
    points, _ = client.scroll(CFG.qdrant_collection, limit=4000, with_payload=True, scroll_filter=qmodels.Filter(
        must=[qmodels.FieldCondition(key="dtad_id", match=qmodels.MatchValue(value=tender))]))
    best = None
    for p in points:
        pl = p.payload
        if Path(pl.get("rel_path", "")).name == name and int(pl["page_start"]) <= page <= int(pl["page_end"]):
            text = re.sub(r"\s+", " ", pl["text"])
            if quote and quote in text:
                return text
            best = best or text
    return best or ""


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", default=str(HERE / "datasets" / "g_de_en_48.json"))
    p.add_argument("--split", default="dev", choices=["all", "dev", "test"])
    p.add_argument("--out", default=None)
    args = p.parse_args()

    questions = json.loads(Path(args.dataset).read_text(encoding="utf-8"))["questions"]
    groups: dict[str, list[dict]] = defaultdict(list)
    for q in questions:
        if args.split == "all" or q.get("split", "dev") == args.split:
            groups[q.get("pair_id", q["id"])].append(q)

    client = QdrantClient(url=CFG.qdrant_url, prefer_grpc=False, timeout=60)
    meta = pd.read_excel(CFG.metadata_path, dtype=str)
    meta.columns = [c.strip().replace(" ", "_").replace("-", "_").lower() for c in meta.columns]
    out = Path(args.out or HERE / f"verify_{args.split}.md")

    lines = [f"# Check the {args.split} questions ({len(groups)} pairs)", "",
             "Work through the pairs top to bottom. For each pair, do the **Check** step, decide, and note the result "
             "in the box. Then record it with `python evaluation/verify_questions.py --split " + args.split + "` "
             "(y = correct, c = correct it, d = drop, s = skip).", "",
             "**A question is good when:** a real person could ask it, it has one clear answer, and that answer is on the "
             "page (or in the metadata row) named below. Drop it otherwise.", ""]
    for n, (pair, qs) in enumerate(groups.items(), 1):
        first = qs[0]
        lines += [f"## {n}. {pair} ({first['category']})", ""]
        if first.get("review_hint"):
            lines += [f"> **Flagged as doubtful:** {first['review_hint']}", ""]
        for q in qs:
            lines += [f"- **{q['language'].upper()}:** {q['question']}", f"  - expected: {q['expected_answer']}"]
        lines.append("")
        tids = first["required_tender_ids"]
        if first["required_files"]:
            quote = re.search(r"'([^']+)'", first["evidence"])
            quote = quote.group(1) if quote else ""
            for tid, name, page in zip(tids, first["required_files"], first["required_pages"]):
                path = next((CFG.extract_dir / tid).rglob(name), None)
                text = page_text(client, tid, name, page, quote)
                i = max(text.find(quote), 0) if quote else 0
                lines += [f"**Check:** open `{path or 'NOT FOUND: ' + name}` at **page {page}** (Ctrl+click the path in VS Code, or "
                          "the verify script opens it for you) and find the expected answer.", ""]
                if text:
                    lines += [f"Text the index holds for that page: *...{text[max(0, i - 150): i + 300]}...*", ""]
        elif first["answerable"]:
            lines += ["**Check:** the answer comes from the metadata table (`data/metadata/cleaned_metadata.xlsx`). Compare:", ""]
            for tid in tids:
                row = meta[meta["dtad_id"] == tid]
                if row.empty:
                    lines.append(f"- tender {tid}: **not found in the Excel**, drop or correct")
                    continue
                lines += [f"- tender {tid}:"] + [f"  - {c}: {str(row.iloc[0].get(c, ''))[:150]}" for c in SHOW if c in row.columns]
            lines.append("")
        else:
            lines += ["**Check (meant to be unanswerable):** the answer must NOT be in the documents. Open the folder "
                      + ", ".join(f"`{CFG.extract_dir / t}`" for t in tids)
                      + " and search the PDFs (Ctrl+F) for the award or result named in the question. "
                        "If you find it, drop the question; if not, the expected answer is right.", ""]
        lines += ["Result: [ ] y correct   [ ] c correct it   [ ] d drop   [ ] s skip", "", "---", ""]
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"written: {out}  ({len(groups)} pairs)")


if __name__ == "__main__":
    sys.exit(main())
