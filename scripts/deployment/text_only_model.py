"""Make a text-only copy of gemma3:4b in Ollama: the same language model without the part that reads pictures.

    ollama pull gemma3:4b
    python scripts/deployment/text_only_model.py          # creates gemma3-text:4b, needs no extra disk space

Ollama also loads the picture part, about 0.9 GB that PageProof never uses. Beside the embedder and the reranker that
overfills an 8 GB card: Windows then moves models in and out for every question, and an answer took 10 to 30 s instead of 3.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import tempfile
from pathlib import Path


def text_only(modelfile: str) -> str:
    """The Modelfile without its second FROM line (the picture part) and without comments."""
    lines, seen = [], False
    for line in modelfile.splitlines():
        if line.startswith("#") or (seen and re.match(r"FROM\s", line)):
            continue
        seen = seen or bool(re.match(r"FROM\s", line))
        lines.append(line)
    return "\n".join(lines) + "\n"


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--source", default="gemma3:4b")
    p.add_argument("--name", default="gemma3-text:4b")
    args = p.parse_args()
    shown = subprocess.run(["ollama", "show", args.source, "--modelfile"], capture_output=True, text=True, encoding="utf-8", check=True).stdout
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "Modelfile"
        path.write_text(text_only(shown), encoding="utf-8")
        subprocess.run(["ollama", "create", args.name, "-f", str(path)], check=True)


if __name__ == "__main__":
    main()
