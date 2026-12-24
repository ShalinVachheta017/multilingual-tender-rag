"""The local answer model (Ollama): one call, one streamed call, and the options both share."""
from __future__ import annotations

from typing import Any, Dict, Iterator

import requests

from .config import CFG

UNAVAILABLE = "[LLM unavailable"


def llm_options(cfg=CFG, **extra) -> Dict[str, Any]:
    """The same num_ctx for every call: Ollama reloads the model when it changes, and a reload costs seconds."""
    return {"temperature": 0.2, "top_p": 0.9, "num_predict": 320, "num_ctx": int(cfg.llm_num_ctx), **extra}


def ask_llm(prompt: str, model: str, cfg=CFG) -> str:
    """Call Ollama with the Python client; if that fails, try its HTTP API."""
    options = llm_options(cfg)
    try:
        import ollama
        reply = ollama.chat(model=model, messages=[{"role": "user", "content": prompt}], options=options,
                            keep_alive=cfg.llm_keep_alive)
        return reply["message"]["content"].strip()
    except Exception as client_error:
        try:
            r = requests.post("http://127.0.0.1:11434/api/generate", timeout=120,
                              json={"model": model, "prompt": prompt, "options": options, "stream": False,
                                    "keep_alive": cfg.llm_keep_alive})
            r.raise_for_status()
            return (r.json().get("response") or "").strip() or "[LLM returned empty response]"
        except Exception as http_error:
            return (f"{UNAVAILABLE} - Ollama: {client_error}, API: {http_error}] "
                    "Based on the context, I found relevant documents but cannot generate an answer.")


def stream_llm(prompt: str, model: str, cfg, info: Dict[str, Any]) -> Iterator[str]:
    """Yield the model's answer piece by piece. Ollama reuses its prompt cache (the start of the prompt that is
    identical to the last request) as long as the model stays loaded, which `keep_alive` and a fixed `num_ctx` ensure."""
    try:
        import ollama
        for part in ollama.chat(model=model, messages=[{"role": "user", "content": prompt}], options=llm_options(cfg),
                                stream=True, keep_alive=cfg.llm_keep_alive):
            delta = part["message"]["content"]
            if delta:
                yield delta
            if part.get("done"):
                info["prompt_eval_s"] = float(part.get("prompt_eval_duration") or 0) / 1e9
                info["prompt_tokens"] = part.get("prompt_eval_count")
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)
        yield f"{UNAVAILABLE} - Ollama: {e}]"
