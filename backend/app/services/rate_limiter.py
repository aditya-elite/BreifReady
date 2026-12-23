"""In-memory sliding-window per-IP rate limiter with a short window and a daily cap.

Limits: counters live in process memory, reset on restart and apply per instance; shared NATs
share a bucket; a determined attacker can rotate IPs. That is proportionate for this MVP: the
provider-side spending limit is the final cost safeguard.
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

MINUTE = 60.0
DAY = 86_400.0


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    retry_after_s: int = 0
    reason: str | None = None  # "minute" | "day" | "capacity"


class SlidingWindowRateLimiter:
    def __init__(
        self,
        per_minute: int,
        per_day: int,
        *,
        clock: Callable[[], float] = time.monotonic,
        max_tracked_ips: int = 50_000,
    ) -> None:
        if per_minute < 1 or per_day < 1 or max_tracked_ips < 1:
            raise ValueError("rate limits and tracking capacity must be at least 1")
        self.per_minute = per_minute
        self.per_day = per_day
        self._clock = clock
        self._max_tracked = max_tracked_ips
        self._hits: dict[str, deque[float]] = {}  # one deque per IP, covering the last day
        self._lock = threading.Lock()
        self._calls = 0

    def check(self, ip: str) -> RateLimitDecision:
        """Record an attempt for `ip` if allowed. Rejected attempts are NOT recorded, so a
        blocked client is released as soon as its window clears."""
        now = self._clock()
        with self._lock:
            self._calls += 1
            if self._calls % 256 == 0:
                self._prune(now)
            # Never evict a live bucket to let a new peer bypass its limit.
            # At saturation fail closed; reuse slots after periodic expiry.
            if ip not in self._hits and len(self._hits) >= self._max_tracked:
                return RateLimitDecision(False, 60, "capacity")
            hits = self._hits.setdefault(ip, deque())
            while hits and now - hits[0] >= DAY:
                hits.popleft()

            if len(hits) >= self.per_day:
                retry = math.ceil(DAY - (now - hits[0]))
                return RateLimitDecision(False, max(retry, 1), "day")

            recent = [t for t in hits if now - t < MINUTE]
            if len(recent) >= self.per_minute:
                retry = math.ceil(MINUTE - (now - recent[0]))
                return RateLimitDecision(False, max(retry, 1), "minute")

            hits.append(now)
            return RateLimitDecision(True)

    def _prune(self, now: float) -> None:
        for ip in list(self._hits):
            hits = self._hits[ip]
            while hits and now - hits[0] >= DAY:
                hits.popleft()
            if not hits:
                del self._hits[ip]
