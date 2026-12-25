"""Step 2a of 3: read, OCR and chunk every PDF once, and save the chunks to one file.

    python scripts/data_processing/prepare_chunks.py --workers 12
    python scripts/data_processing/prepare_chunks.py --tenders 20046891 20046904   # a few tenders only

The result (data/chunks/chunks_s<size>_o<overlap>.jsonl) is then embedded by as many models as you like with
    python scripts/data_processing/embed.py --from-chunks
without reading or OCR-ing a single PDF again. That is the slow, CPU-bound half of indexing, done once.
The file is written to a temporary name first and renamed at the end, so an interrupted run leaves no half file.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from pathlib import Path

from tqdm import tqdm

from src.core.awake import keep_awake
from src.core.config import CFG
from src.core.prepare import init_worker, prepare_record


def main() -> None:
    p = argparse.ArgumentParser(description="Read, OCR and chunk all PDFs once and save the chunks.")
    p.add_argument("--extract-dir", default=str(CFG.extract_dir), help="folder with one sub-folder per tender")
    p.add_argument("--out", default=None, help="output file (default: data/chunks/chunks_s<size>_o<overlap>.jsonl)")
    p.add_argument("--workers", type=int, default=8, help="processes that read and OCR in parallel")
    p.add_argument("--chunk-size", type=int, default=CFG.chunk_size)
    p.add_argument("--chunk-overlap", type=int, default=CFG.chunk_overlap)
    p.add_argument("--tenders", nargs="+", metavar="ID", help="only these tender ids")
    p.add_argument("--formats", nargs="+", default=["pdf"], metavar="EXT",
                   help="file types to read: pdf docx docm xlsx xlsm x83 (default: pdf). "
                        "Without pdf, writes a separate file with only those formats (to append to a copy of a collection).")
    args = p.parse_args()

    CFG.chunk_size, CFG.chunk_overlap = args.chunk_size, args.chunk_overlap
    base = Path(args.extract_dir)
    wanted = set()
    for name in args.formats:
        wanted.add(name.lower().lstrip("."))          # "PDF" and ".pdf" mean pdf
    formats = sorted(wanted)
    default_out = CFG.chunks_path
    if formats != ["pdf"]:
        default_out = CFG.chunks_path.with_name(f"{CFG.chunks_path.stem}_{'-'.join(formats)}.jsonl")
    out = Path(args.out or default_out)
    pdfs = find_files(base, args.tenders, formats)
    if not pdfs:
        sys.exit(f"No {', '.join(formats)} files found in {base}")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(".jsonl.tmp")
    print(f"{len(pdfs)} PDFs | chunks {args.chunk_size}/{args.chunk_overlap} | {args.workers} workers -> {out}")

    keep_awake()
    started = time.time()
    n_chunks = n_ocr = 0
    problems: list[str] = []
    empty = 0
    with ProcessPoolExecutor(max_workers=args.workers, initializer=init_worker) as pool, \
            tmp.open("w", encoding="utf-8") as f:
        results = pool.map(prepare_record, pdfs, repeat(base), repeat(args.chunk_size), repeat(args.chunk_overlap))
        for rec in tqdm(results, total=len(pdfs), desc="PDFs", unit="file"):
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n_chunks += len(rec["chunks"])
            n_ocr += rec["ocr_pages"]
            empty += not rec["chunks"] and not rec["error"]
            if rec["error"]:
                problems.append(f"{rec['rel_path']}: {rec['error']}")
    tmp.replace(out)

    print(f"\nDone in {time.time() - started:.0f}s: {len(pdfs)} PDFs, {n_chunks} chunks, {n_ocr} pages OCR'd, "
          f"{empty} PDFs without any text, {len(problems)} with errors")
    for line in problems[:10]:
        print("  error:", line)
    print(f"written: {out}\nNext: python scripts/data_processing/build_collections.py bge-m3")


def find_files(base: Path, tenders: list[str] | None, formats: list[str]) -> list[Path]:
    """All files of these types, under the whole folder or only under the named tenders."""
    roots = [base]
    if tenders:
        roots = []
        for tender_id in tenders:
            roots.append(base / tender_id)
    found = []
    for root in roots:
        for extension in formats:
            for path in root.rglob(f"*.{extension}"):
                if path.is_file():                     # a folder can be named "x.pdf"
                    found.append(path)
    return sorted(found)


if __name__ == "__main__":
    sys.exit(main())
