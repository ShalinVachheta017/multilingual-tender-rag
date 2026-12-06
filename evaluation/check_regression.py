"""Regression gate: fail (exit 1) if a new retrieval result is worse than the saved baseline.

    python evaluation/check_regression.py evaluation/results/baseline.json evaluation/results/<new>.json

Run it after every change, before committing. GitHub's CI has no corpus or GPU, so this gate runs locally;
CI runs the unit tests. A drop larger than the tolerance (default 0.05 = 5 points) on any metric fails.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

METRICS = ["tender_recall@5", "evidence_recall@1", "evidence_recall@5", "evidence_mrr@10"]


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("baseline")
    p.add_argument("new")
    p.add_argument("--tolerance", type=float, default=0.05)
    args = p.parse_args()
    old = json.loads(Path(args.baseline).read_text(encoding="utf-8"))["summary"]
    new = json.loads(Path(args.new).read_text(encoding="utf-8"))["summary"]
    failed = False
    for group in old:
        if group not in new:
            continue
        for m in METRICS:
            delta = new[group][m] - old[group][m]
            bad = delta < -args.tolerance
            failed |= bad
            print(f"{'FAIL' if bad else 'ok  '} {group:4} {m:18} {old[group][m]:.3f} -> {new[group][m]:.3f} ({delta:+.3f})")
    print("regression found" if failed else "no regression")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
