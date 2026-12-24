"""Does Ollama's prompt cache help? Measure the model's own prompt-reading time for repeated and fresh prompts.

    python evaluation/measure_prompt_cache.py

Ollama keeps the processed start of the last prompt in memory while the model stays loaded, and reuses it when the next
prompt begins with the same text. This script sends, with the exact options the app uses:
  1. a cold start (model unloaded first), 2. a fresh question, 3. the SAME prompt again (full prefix hit),
  4. a different question whose passages differ (only the instruction text at the start is shared).
It prints Ollama's `prompt_eval_duration` for each, so the claim "prompt caching" is a measured number, not an assumption.
Run it while no other request is being served.
"""
from __future__ import annotations

import sys
import time

import ollama

from src.core.config import CFG
from src.core.citations import build_sources
from src.core.llm import llm_options
from src.core.qa import build_prompt
from src.core.retrieval import Hit

PASSAGE_A = "Bindefrist endet am 03.06.2023. Die Zuschlagsfrist beträgt 30 Kalendertage nach Ablauf der Angebotsfrist. " * 12
PASSAGE_B = "Mit dem Angebot sind Eigenerklärung zur Eignung und Nachweis der Berufshaftpflichtversicherung einzureichen. " * 12


def hit(text: str, page: int) -> Hit:
    return Hit(text=text, score=0.03, payload={"page_start": page, "page_end": page}, page=page, source="x/doc.pdf", rerank_score=0.9)


def run(prompt: str) -> dict:
    t0 = time.perf_counter()
    r = ollama.chat(model=CFG.llm_model, messages=[{"role": "user", "content": prompt}],
                    options=llm_options(num_predict=8), keep_alive=CFG.llm_keep_alive)
    return {"wall_s": round(time.perf_counter() - t0, 2), "prompt_tokens": r.get("prompt_eval_count"),
            "prompt_eval_s": round(float(r.get("prompt_eval_duration") or 0) / 1e9, 3)}


def main() -> None:
    p_a = build_prompt("Bis wann ist der Bieter gebunden?", build_sources([hit(PASSAGE_A, 1)], 6000))
    p_b = build_prompt("Welche Nachweise sind einzureichen?", build_sources([hit(PASSAGE_B, 3)], 6000))
    ollama.chat(model=CFG.llm_model, messages=[], keep_alive=0)           # unload the model
    time.sleep(2)
    rows = [("cold start (model was unloaded)", run(p_a)), ("fresh question, model loaded, prompt A again after other work", None),
            ("same prompt again", run(p_a)), ("different question and passages", run(p_b)), ("same prompt as the line above", run(p_b))]
    rows[1] = ("another prompt right after load", run(p_b))
    print(f"model {CFG.llm_model}, num_ctx {CFG.llm_num_ctx}, keep_alive {CFG.llm_keep_alive}")
    print(f"{'case':60} {'wall s':>7} {'prompt tokens':>14} {'prompt read s':>14}")
    for name, r in rows:
        print(f"{name:60} {r['wall_s']:7.2f} {r['prompt_tokens']!s:>14} {r['prompt_eval_s']:14.3f}")


if __name__ == "__main__":
    sys.exit(main())
