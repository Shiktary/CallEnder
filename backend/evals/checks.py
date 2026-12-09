"""Comparing a parse result with what a case expects. Only what a case names is checked."""

from dataclasses import dataclass, field
from datetime import time
from typing import Any

from app.parsing import ParseResult

_UNSET: Any = object()


@dataclass(frozen=True)
class Case:
    text: str
    # Draft field -> expected value as text ("2026-12-10", "15:00"), or None for "left empty".
    fields: dict[str, Any] = field(default_factory=dict)
    guests: list[str] | None = None
    # Named Recurrence fields (weekdays as lowercase names), or None for "no repetition".
    recurrence: Any = _UNSET
    location_contains: str | None = None
    needs_assumption: bool = False
    needs_warning: bool = False


def _as_text(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, time):
        return f"{value:%H:%M}"
    return str(value)


def check(case: Case, result: ParseResult) -> list[str]:
    """Human-readable failures; empty means the case passed."""
    failures: list[str] = []
    draft = result.draft
    for name, expected in case.fields.items():
        actual = _as_text(getattr(draft, name))
        if actual != expected:
            failures.append(f"{name}: expected {expected!r}, got {actual!r}")

    if case.guests is not None:
        expected_guests = sorted(email.lower() for email in case.guests)
        actual_guests = sorted(email.lower() for email in draft.guests)
        if actual_guests != expected_guests:
            failures.append(f"guests: expected {expected_guests}, got {actual_guests}")

    if case.recurrence is not _UNSET:
        failures.extend(_check_recurrence(case.recurrence, result))

    if (
        case.location_contains is not None
        and case.location_contains.lower() not in (draft.location or "").lower()
    ):
        failures.append(f"location: expected to contain {case.location_contains!r}")
    if case.needs_assumption and not result.assumptions:
        failures.append("assumptions: expected at least one")
    if case.needs_warning and not result.warnings:
        failures.append("warnings: expected at least one")
    return failures


def _check_recurrence(expected: dict[str, Any] | None, result: ParseResult) -> list[str]:
    actual = result.draft.recurrence
    if expected is None:
        return [] if actual is None else [f"recurrence: expected none, got {actual.frequency}"]
    if actual is None:
        return ["recurrence: expected one, got none"]
    dumped = actual.model_dump(mode="json")
    wrong = [
        f"recurrence.{name}: expected {value!r}, got {dumped[name]!r}"
        for name, value in expected.items()
        if dumped[name] != value
    ]
    return wrong
