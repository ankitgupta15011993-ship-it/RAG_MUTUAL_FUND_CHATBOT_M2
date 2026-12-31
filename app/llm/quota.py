"""Shared Groq request and token limits with an injectable clock."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass, field

from app.config import Settings, get_settings

Clock = Callable[[], float]


def estimate_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


def parse_retry_after(value: str | None) -> float:
    if not value:
        return 1.0
    try:
        return max(0.0, float(value))
    except ValueError:
        return 1.0


@dataclass
class Quota:
    rpm: int
    rpd: int
    tpm: int
    tpd: int
    max_completion_tokens: int
    clock: Clock = time.time
    blocked: bool = False
    paused_until: float = 0.0
    header_remaining_requests: int | None = None
    header_remaining_tokens: int | None = None
    _requests: list[float] = field(default_factory=list)
    _tokens: list[tuple[float, int]] = field(default_factory=list)
    _day: str = ""
    _day_requests: int = 0
    _day_tokens: int = 0

    @classmethod
    def from_settings(cls, settings: Settings | None = None, clock: Clock = time.time) -> Quota:
        settings = settings or get_settings()
        return cls(
            rpm=settings.llm_rpm,
            rpd=settings.llm_rpd,
            tpm=settings.llm_tpm,
            tpd=settings.llm_tpd,
            max_completion_tokens=settings.llm_max_completion_tokens,
            clock=clock,
        )

    def _now(self) -> float:
        return float(self.clock())

    def _day_key(self, now: float) -> str:
        return time.strftime("%Y-%m-%d", time.gmtime(now))

    def _roll(self, now: float) -> None:
        day = self._day_key(now)
        if day != self._day:
            self._day = day
            self._day_requests = 0
            self._day_tokens = 0
        cutoff = now - 60
        self._requests = [stamp for stamp in self._requests if stamp > cutoff]
        self._tokens = [(stamp, count) for stamp, count in self._tokens if stamp > cutoff]

    def _minute_tokens(self) -> int:
        return sum(count for _, count in self._tokens)

    def can_reserve(self, prompt_tokens: int, completion_tokens: int | None = None) -> bool:
        now = self._now()
        self._roll(now)
        if self.blocked or now < self.paused_until:
            return False
        completion_tokens = self.max_completion_tokens if completion_tokens is None else completion_tokens
        need = prompt_tokens + completion_tokens
        if len(self._requests) >= self.rpm or self._day_requests >= self.rpd:
            return False
        if self._minute_tokens() + need > self.tpm or self._day_tokens + need > self.tpd:
            return False
        if self.header_remaining_requests is not None and self.header_remaining_requests <= 0:
            return False
        if self.header_remaining_tokens is not None and need > self.header_remaining_tokens:
            return False
        return True

    def reserve(self, prompt_tokens: int, completion_tokens: int | None = None) -> int:
        completion_tokens = self.max_completion_tokens if completion_tokens is None else completion_tokens
        if not self.can_reserve(prompt_tokens, completion_tokens):
            raise RuntimeError("quota exhausted")
        now = self._now()
        need = prompt_tokens + completion_tokens
        self._requests.append(now)
        self._tokens.append((now, need))
        self._day_requests += 1
        self._day_tokens += need
        if self.header_remaining_requests is not None:
            self.header_remaining_requests = max(0, self.header_remaining_requests - 1)
        if self.header_remaining_tokens is not None:
            self.header_remaining_tokens = max(0, self.header_remaining_tokens - need)
        return need

    def reconcile(self, reserved: int, prompt_tokens: int, completion_tokens: int) -> None:
        actual = max(0, prompt_tokens) + max(0, completion_tokens)
        delta = actual - reserved
        if not self._tokens:
            return
        stamp, count = self._tokens[-1]
        self._tokens[-1] = (stamp, max(0, count + delta))
        self._day_tokens = max(0, self._day_tokens + delta)
        if self.header_remaining_tokens is not None:
            self.header_remaining_tokens = max(0, self.header_remaining_tokens - delta)

    def pause(self, seconds: float) -> None:
        self.paused_until = max(self.paused_until, self._now() + max(0.0, seconds))

    def disable(self) -> None:
        self.blocked = True

    def sync_headers(self, headers: dict[str, str]) -> None:
        remaining_requests = headers.get("x-ratelimit-remaining-requests")
        remaining_tokens = headers.get("x-ratelimit-remaining-tokens")
        if remaining_requests is not None:
            try:
                self.header_remaining_requests = int(float(remaining_requests))
                self._day_requests = max(0, self.rpd - self.header_remaining_requests)
            except ValueError:
                pass
        if remaining_tokens is not None:
            try:
                self.header_remaining_tokens = int(float(remaining_tokens))
            except ValueError:
                pass
