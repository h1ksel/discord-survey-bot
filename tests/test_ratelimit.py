"""Per-user message limit (sliding window), with a fake clock."""
from ratelimit import RateLimiter


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def test_allows_burst_then_asks_to_wait_until_oldest_expires():
    clock = Clock()
    rl = RateLimiter(max_calls=3, window_s=30, clock=clock)
    for _ in range(3):
        assert rl.wait_time(1) == 0
        rl.record(1)
        clock.t += 1
    assert rl.wait_time(1) == 27  # oldest call (t=0) frees at t=30, now t=3
    clock.t = 30
    assert rl.wait_time(1) == 0


def test_users_are_independent():
    rl = RateLimiter(max_calls=1, window_s=30, clock=Clock())
    rl.record(1)
    assert rl.wait_time(1) > 0 and rl.wait_time(2) == 0
