"""Per-respondent message limit: protects the Gemini free-tier quota from spam. No Discord.

Sliding window: at most MAX_CALLS AI-handled messages per WINDOW_S seconds per user.
A message over the limit is not dropped: the caller waits until a slot frees up, and only if
that would take longer than MAX_WAIT_S does it ask the user to resend.
Commands (стоп / пропустити / назад) and buttons never reach the limiter: they cost no AI calls.
"""
from __future__ import annotations

import time
from collections import defaultdict, deque

MAX_CALLS = 5
WINDOW_S = 30.0
MAX_WAIT_S = 15.0


class RateLimiter:
    def __init__(self, max_calls: int = MAX_CALLS, window_s: float = WINDOW_S, clock=time.monotonic) -> None:
        self.max_calls, self.window_s, self.clock = max_calls, window_s, clock
        self._calls: defaultdict[int, deque[float]] = defaultdict(deque)

    def wait_time(self, user_id: int) -> float:
        """Seconds until this user may make one more AI-handled message (0 = right now)."""
        now = self.clock()
        calls = self._calls[user_id]
        while calls and now - calls[0] >= self.window_s:
            calls.popleft()
        if len(calls) < self.max_calls:
            return 0.0
        return self.window_s - (now - calls[0])

    def record(self, user_id: int) -> None:
        self._calls[user_id].append(self.clock())
