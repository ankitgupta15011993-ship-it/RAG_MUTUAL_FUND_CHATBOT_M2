"""Per-IP rate limits and client IP extraction for /ask."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from fastapi import Request

MINUTE = 60
DAY = 24 * 60 * 60


def client_ip(request: Request) -> str:
    """Use the originating client IP that Render places in X-Forwarded-For."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        first = forwarded.split(",")[0].strip()
        if first:
            return first
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


class IpRateLimiter:
    def __init__(
        self,
        per_minute: int,
        per_day: int,
        clock: Callable[[], float] | None = None,
    ):
        self.per_minute = per_minute
        self.per_day = per_day
        self._clock = clock or time.time
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, ip: str) -> bool:
        now = self._clock()
        with self._lock:
            stamps = self._hits[ip]
            cutoff = now - DAY
            while stamps and stamps[0] <= cutoff:
                stamps.popleft()
            minute_hits = sum(1 for stamp in stamps if stamp > now - MINUTE)
            if minute_hits >= self.per_minute or len(stamps) >= self.per_day:
                return False
            stamps.append(now)
            return True
