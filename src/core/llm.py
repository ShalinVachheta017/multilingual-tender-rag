"""The local answer model (Ollama): one call that replies in JSON, and the options every call shares."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Dict

from .config import CFG

UNAVAILABLE = "[LLM unavailable"


@lru_cache(maxsize=2)
def client(timeout_s: int = 0):
    """Ollama with a time limit. Without one a stuck model blocks the question, and its place in the queue, for ever."""
    import ollama
    return ollama.Client(timeout=timeout_s or CFG.llm_timeout_s)


def llm_options(cfg=CFG, **extra) -> Dict[str, Any]:
    """The same num_ctx for every call: Ollama reloads the model when it changes, and a reload costs seconds."""
    return {"temperature": 0.2, "top_p": 0.9, "num_predict": 320, "num_ctx": int(cfg.llm_num_ctx), **extra}


def ask_json(prompt: str, schema: Dict[str, Any], model: str, cfg=CFG, max_tokens: int = 320) -> Dict[str, Any]:
    """One reply in the given JSON schema, always the same for the same prompt (temperature 0). Raises when Ollama fails."""
    reply = client().chat(model=model, messages=[{"role": "user", "content": prompt}], format=schema,
                        options=llm_options(cfg, temperature=0, num_predict=max_tokens), keep_alive=cfg.llm_keep_alive,
                        think=False)      # a "thinking" model spends its whole budget before the JSON starts
    return json.loads(reply["message"]["content"])
