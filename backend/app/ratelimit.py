"""A sliding-window request limiter, kept in memory.

It lives in one process and forgets everything on restart, which is enough for a small
app with a single backend. Use a shared store if the backend is ever run more than once.
"""

import math
import time
from collections import defaultdict, deque
from collections.abc import Callable, Hashable


class RateLimiter:
    def __init__(
        self,
        limit: int,
        window_seconds: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._limit = limit
        self._window = window_seconds
        self._clock = clock
        self._hits: defaultdict[Hashable, deque[float]] = defaultdict(deque)

    def retry_after(self, key: Hashable) -> int | None:
        """Record a request. Return None if allowed, else the seconds to wait (not recorded)."""
        now = self._clock()
        hits = self._hits[key]
        while hits and now - hits[0] >= self._window:
            hits.popleft()
        if len(hits) >= self._limit:
            return max(1, math.ceil(hits[0] + self._window - now))
        hits.append(now)
        return None
