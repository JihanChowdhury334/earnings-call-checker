from __future__ import annotations

import itertools

import pytest

from spincheck.sources.edgar.ratelimit import RateLimiter
from tests.unit.edgar.conftest import FakeClock


def test_first_request_does_not_wait(clock: FakeClock) -> None:
    RateLimiter(5, clock).acquire()
    assert clock.sleeps == []


def test_requests_are_spaced(clock: FakeClock) -> None:
    limiter = RateLimiter(5, clock)
    starts = []
    for _ in range(11):
        limiter.acquire()
        starts.append(clock.t)
    gaps = [b - a for a, b in itertools.pairwise(starts)]
    assert all(g == pytest.approx(0.2) for g in gaps)
    # No one-second window ever contains more than 5 request starts.
    for s in starts:
        assert sum(1 for t in starts if s <= t < s + 1.0 - 1e-9) <= 5


def test_no_wait_after_idle_period(clock: FakeClock) -> None:
    limiter = RateLimiter(5, clock)
    limiter.acquire()
    clock.t += 10
    limiter.acquire()
    assert clock.sleeps == []


def test_rejects_non_positive_rate(clock: FakeClock) -> None:
    with pytest.raises(ValueError):
        RateLimiter(0, clock)
