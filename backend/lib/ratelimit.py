"""
Tiny in-memory per-IP rate limiter for endpoints that spend the shared free
Groq quota (OCR, voice). Good enough for a single free-tier instance.
"""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request

_hits: dict[tuple[str, str], deque] = defaultdict(deque)


def client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "?")


def limiter(bucket: str, per_hour: int):
    """FastAPI dependency: allow `per_hour` calls per IP per bucket."""
    per_hour = int(os.getenv(f"RATE_LIMIT_{bucket.upper()}_PER_HOUR", per_hour))

    def dep(request: Request) -> None:
        now = time.monotonic()
        q = _hits[(bucket, client_ip(request))]
        while q and now - q[0] > 3600:
            q.popleft()
        if len(q) >= per_hour:
            raise HTTPException(status_code=429, detail={
                "error": True, "code": "RATE_LIMITED",
                "message": "Too many scans from this device in the last hour. "
                           "Please type the medicines instead, or try again later.",
                "recoverable": True, "fallback_action": "manual_entry"})
        q.append(now)
        if len(_hits) > 50_000:      # bound memory
            _hits.clear()
    return dep
