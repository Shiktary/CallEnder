"""A stand-in for `genai.Client`, so the real Gemini parser runs without the API."""

from types import SimpleNamespace
from typing import Any


class FakeGenAI:
    """Returns a canned reply or raises, and records each call."""

    def __init__(self, reply: object = None, error: Exception | None = None) -> None:
        self.reply = reply
        self.error = error
        self.calls: list[dict[str, Any]] = []
        self.aio = SimpleNamespace(models=SimpleNamespace(generate_content=self._generate))

    async def _generate(self, **kwargs: Any) -> object:
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return self.reply
