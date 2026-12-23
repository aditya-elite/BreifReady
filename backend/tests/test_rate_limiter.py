"""Sliding-window rate limiter: minute window and daily cap, per IP."""
from __future__ import annotations

import pytest

from app.services.rate_limiter import DAY, MINUTE, SlidingWindowRateLimiter


class Clock:
    def __init__(self) -> None:
        self.t = 1000.0

    def __call__(self) -> float:
        return self.t

    def advance(self, s: float) -> None:
        self.t += s


def make(per_min=5, per_day=50):
    clock = Clock()
    return SlidingWindowRateLimiter(per_min, per_day, clock=clock), clock


def test_minute_limit_blocks_the_sixth_request():
    rl, _ = make()
    assert all(rl.check("1.1.1.1").allowed for _ in range(5))
    d = rl.check("1.1.1.1")
    assert not d.allowed and d.reason == "minute" and 1 <= d.retry_after_s <= 60


def test_minute_window_slides_rather_than_resetting_in_buckets():
    rl, clock = make()
    for _ in range(5):
        rl.check("ip")
        clock.advance(10)  # requests at t=0,10,20,30,40
    assert not rl.check("ip").allowed  # t=50: all 5 still inside the last minute
    clock.advance(10.1)  # t=60.1: the first request has left the window
    assert rl.check("ip").allowed
    assert not rl.check("ip").allowed  # window is full again


def test_retry_after_matches_oldest_hit():
    rl, clock = make()
    for _ in range(5):
        rl.check("ip")
    clock.advance(20)
    assert rl.check("ip").retry_after_s == 40


def test_rejected_requests_do_not_extend_the_block():
    rl, clock = make()
    for _ in range(5):
        rl.check("ip")
    for _ in range(100):
        assert not rl.check("ip").allowed
    clock.advance(MINUTE + 0.1)
    assert rl.check("ip").allowed


def test_daily_cap_enforced_across_minutes():
    rl, clock = make(per_min=5, per_day=12)
    allowed = 0
    for _ in range(20):
        if rl.check("ip").allowed:
            allowed += 1
        clock.advance(61)  # never trips the minute limit
    assert allowed == 12
    d = rl.check("ip")
    assert not d.allowed and d.reason == "day" and d.retry_after_s > 60


def test_daily_cap_releases_after_24_hours():
    rl, clock = make(per_min=100, per_day=3)
    for _ in range(3):
        assert rl.check("ip").allowed
    assert not rl.check("ip").allowed
    clock.advance(DAY + 1)
    assert rl.check("ip").allowed


def test_limits_are_per_ip():
    rl, _ = make(per_min=2, per_day=10)
    assert rl.check("a").allowed and rl.check("a").allowed and not rl.check("a").allowed
    assert rl.check("b").allowed


def test_prune_removes_idle_ips():
    rl, clock = make()
    for i in range(300):
        rl.check(f"ip{i}")
    clock.advance(DAY + 5)
    for _ in range(300):  # trigger periodic prune
        rl.check("active")
    assert len(rl._hits) <= 2


@pytest.mark.parametrize("args", [(0, 5), (5, 0)])
def test_invalid_limits_rejected(args):
    with pytest.raises(ValueError):
        SlidingWindowRateLimiter(*args)
