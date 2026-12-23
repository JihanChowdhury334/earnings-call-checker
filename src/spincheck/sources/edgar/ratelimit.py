"""A minimum-interval rate limiter with an injectable clock (so tests never really sleep)."""

from __future__ import annotations

import threading
import time
from typing import Protocol


class Clock(Protocol):
    def monotonic(self) -> float: ...
    def sleep(self, seconds: float) -> None: ...


class SystemClock:
    def monotonic(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


class RateLimiter:
    """Spaces request starts at least 1/max_per_second apart.

    Spacing (rather than allowing bursts of N per second) keeps us under SEC's limit
    in every one-second window, not just on average.
    """

    def __init__(self, max_per_second: float, clock: Clock | None = None) -> None:
        if max_per_second <= 0:
            raise ValueError("max_per_second must be positive")
        self.interval = 1.0 / max_per_second
        self._clock = clock or SystemClock()
        self._next_allowed = float("-inf")
        self._lock = threading.Lock()

    def acquire(self) -> None:
        """Block until a request may start."""
        with self._lock:
            now = self._clock.monotonic()
            wait = self._next_allowed - now
            if wait > 0:
                self._clock.sleep(wait)
                now = self._clock.monotonic()
            self._next_allowed = max(now, self._next_allowed) + self.interval
