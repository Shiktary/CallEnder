"""A parser that returns a canned result or raises, and remembers how it was called."""

from datetime import datetime

from app.drafts import EventDraft
from app.parsing import ParseResult


class FakeParser:
    def __init__(self) -> None:
        self.result: ParseResult | None = None
        self.error: Exception | None = None
        self.calls: list[tuple[str, datetime, str]] = []

    async def parse(self, text: str, now: datetime, time_zone: str) -> ParseResult:
        self.calls.append((text, now, time_zone))
        if self.error is not None:
            raise self.error
        if self.result is not None:
            return self.result
        return ParseResult(EventDraft(title="Dentist", time_zone=time_zone))
