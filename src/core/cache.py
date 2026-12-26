"""A small thread-safe answer cache (LRU with an expiry time) and rolling latency statistics.

The cache key (see `answer_key` in qa.py) contains everything an answer depends on: the question, which collections
were searched, the version of each collection, the model, the prompt version and the retrieval settings. So an upload,
a deleted document, a model switch or a changed setting never returns an old answer.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque
from typing import Any, Dict, Optional


class AnswerCache:
    def __init__(self, max_entries: int = 500, ttl_s: int = 3600):
        self.max_entries, self.ttl_s = max_entries, ttl_s
        self._data: "OrderedDict[str, tuple[float, Any]]" = OrderedDict()
        self._lock = threading.Lock()
        self.hits = self.misses = 0

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            item = self._data.get(key)
            if item is None or time.monotonic() - item[0] > self.ttl_s:
                self._data.pop(key, None)
                self.misses += 1
                return None
            self._data.move_to_end(key)
            self.hits += 1
            return item[1]

    def put(self, key: str, value: Any) -> None:
        with self._lock:
            self._data[key] = (time.monotonic(), value)
            self._data.move_to_end(key)
            while len(self._data) > self.max_entries:
                self._data.popitem(last=False)

    def clear(self) -> int:
        with self._lock:
            n = len(self._data)
            self._data.clear()
            return n

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            total = self.hits + self.misses
            rate = None
            if total:
                rate = round(self.hits / total, 3)
            return {"entries": len(self._data), "hits": self.hits, "misses": self.misses,
                    "hit_rate": rate, "max_entries": self.max_entries, "ttl_s": self.ttl_s}


class LatencyStats:
    """The last `size` answers: p50 / p95 per stage, how many ran now and how many are waiting."""

    def __init__(self, size: int = 500):
        self._rows: deque = deque(maxlen=size)
        self._lock = threading.Lock()
        self.active = self.waiting = 0
        self.rejected = 0

    def add(self, timings: Dict[str, float], cached: bool, refused: bool) -> None:
        with self._lock:
            self._rows.append({"cached": cached, "refused": refused, **timings})

    def summary(self) -> Dict[str, Any]:
        """How many answers, and the p50 / p95 seconds of every stage."""
        with self._lock:
            rows = list(self._rows)
            out: Dict[str, Any] = {"answers": len(rows), "active": self.active, "waiting": self.waiting, "rejected_busy": self.rejected}
        for stage in ("translate", "search", "rerank", "llm", "total"):
            values = []
            for row in rows:
                if stage in row and not row["cached"]:
                    values.append(row[stage])
            if values:
                out[stage] = self._middle_and_slow(values, 3)
        cached = []
        for row in rows:
            if row["cached"] and "total" in row:
                cached.append(row["total"])
        if cached:
            out["cached_total"] = self._middle_and_slow(cached, 4)
        return out

    @staticmethod
    def _middle_and_slow(values: list, digits: int) -> Dict[str, float]:
        """p50 = the middle value, p95 = only 5% are slower."""
        values = sorted(values)
        slow_position = min(int(0.95 * len(values)), len(values) - 1)
        return {"p50": round(values[len(values) // 2], digits), "p95": round(values[slow_position], digits)}
