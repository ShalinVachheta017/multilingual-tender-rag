"""API key check and a simple per-client rate limit (in memory, one process)."""
from __future__ import annotations

import os
import secrets
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

API_KEY_NAME = "X-API-Key"
REQUESTS_PER_MINUTE = 240   # turning pages and upload progress are requests too; answers are limited by the queue in common.py

api_key_header = APIKeyHeader(name=API_KEY_NAME, auto_error=True)


def _configured_key() -> str | None:
    return os.getenv("RAGBOT_API_KEY") or None  # no default key: an unset key must not mean "open"


async def verify_api_key(api_key: str = Security(api_key_header), request: Request = None) -> str:
    expected = _configured_key()
    if expected is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "RAGBOT_API_KEY is not set on the server")
    if not secrets.compare_digest(api_key.encode(), expected.encode()):
        client = request.client.host if request and request.client else "unknown"
        if not wrong_keys.allow(client):               # guessing is slowed down too
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many wrong keys. Try again in a minute.")
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
    return api_key


class RateLimiter:
    """At most `per_minute` requests per client in any 60-second window."""

    def __init__(self, per_minute: int = REQUESTS_PER_MINUTE):
        self.per_minute = per_minute
        self.requests: dict[str, deque] = defaultdict(deque)

    def allow(self, client_id: str, now: float | None = None) -> bool:
        """True when this client may send one more request."""
        if now is None:
            now = time.monotonic()
        recent = self.requests[client_id]                    # times of this client's requests
        while recent and recent[0] <= now - 60:              # forget what is older than a minute
            recent.popleft()
        if len(recent) >= self.per_minute:
            return False
        recent.append(now)
        return True


rate_limiter = RateLimiter()
wrong_keys = RateLimiter(per_minute=20)


async def check_rate_limit(request: Request) -> None:
    if request.client:
        client = request.client.host                     # per client, not per shared key
    else:
        client = "unknown"
    if not rate_limiter.allow(client):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS,
                            f"Rate limit exceeded. Maximum {REQUESTS_PER_MINUTE} requests per minute.")
