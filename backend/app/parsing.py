"""What turns a sentence into an event draft, independent of which model does it.

The model's answer is never trusted: the draft it produces is still incomplete or wrong
in places, and the user reviews it. The one thing this module enforces itself is that a
guest address must come from the user's own words.
"""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from app.drafts import EventDraft


class ParserUnavailableError(Exception):
    """The model could not be reached or refused the request. Trying again may work."""


class ParserResponseError(Exception):
    """The model answered, but not with a usable draft."""


@dataclass(frozen=True)
class ParseResult:
    draft: EventDraft
    # Values the model chose without being told (for example a one-hour duration).
    assumptions: list[str] = field(default_factory=list)
    # Things the user should check, including guests that were dropped.
    warnings: list[str] = field(default_factory=list)


class EventParser(Protocol):
    async def parse(self, text: str, now: datetime, time_zone: str) -> ParseResult: ...


def keep_only_guests_in_text(candidates: list[str], text: str) -> tuple[list[str], list[str]]:
    """Split model-suggested guests into those written in `text` and warnings about the rest.

    A suggestion counts only if it appears as a whole address, in any letter case. Warnings
    are shown to the user, who owns the text, and must never reach logs.
    """
    kept: list[str] = []
    warnings: list[str] = []
    for candidate in candidates:
        if _appears_as_address(candidate, text):
            kept.append(candidate)
        else:
            warnings.append(
                f"Left out guest “{candidate}”: no email address for it was in your text."
            )
    return kept, warnings


def _appears_as_address(candidate: str, text: str) -> bool:
    candidate = candidate.strip()
    if "@" not in candidate:
        return False
    # Not preceded by an address character, not followed by more of the domain or name.
    pattern = rf"(?<![\w.+%-]){re.escape(candidate)}(?![\w-]|\.\w)"
    return re.search(pattern, text, re.IGNORECASE) is not None
