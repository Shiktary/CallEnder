from app.ratelimit import RateLimiter


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_requests_up_to_the_limit_are_allowed_and_the_next_is_refused() -> None:
    limiter = RateLimiter(limit=2, window_seconds=60, clock=Clock())

    assert limiter.retry_after("a") is None
    assert limiter.retry_after("a") is None
    assert limiter.retry_after("a") == 60


def test_the_wait_shrinks_as_time_passes_and_then_requests_are_allowed_again() -> None:
    clock = Clock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.retry_after("a")

    clock.now += 45
    assert limiter.retry_after("a") == 15
    clock.now += 15
    assert limiter.retry_after("a") is None


def test_a_refused_request_does_not_extend_the_wait() -> None:
    clock = Clock()
    limiter = RateLimiter(limit=1, window_seconds=60, clock=clock)
    limiter.retry_after("a")
    clock.now += 30
    limiter.retry_after("a")

    clock.now += 30
    assert limiter.retry_after("a") is None


def test_each_key_has_its_own_allowance() -> None:
    limiter = RateLimiter(limit=1, window_seconds=60, clock=Clock())
    limiter.retry_after("a")

    assert limiter.retry_after("b") is None
