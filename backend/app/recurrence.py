"""How an event repeats, and the RRULE (RFC 5545) built from it.

Only these structured fields are accepted, never rule text, so nothing the model or
the browser writes reaches Google unchecked.
"""

from datetime import UTC, date, datetime, time
from enum import StrEnum
from typing import Literal, Self
from zoneinfo import ZoneInfo

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Weekday(StrEnum):
    MONDAY = "monday"
    TUESDAY = "tuesday"
    WEDNESDAY = "wednesday"
    THURSDAY = "thursday"
    FRIDAY = "friday"
    SATURDAY = "saturday"
    SUNDAY = "sunday"

    @classmethod
    def of(cls, day: date) -> "Weekday":
        return list(cls)[day.weekday()]


class Recurrence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    frequency: Literal["daily", "weekly", "monthly", "yearly"]
    interval: int = Field(default=1, ge=1, le=99)
    weekdays: list[Weekday] = Field(default_factory=list)
    # How the series ends: after `count` events, on `until` (inclusive), or never.
    count: int | None = Field(default=None, ge=1, le=730)
    until: date | None = None

    @model_validator(mode="after")
    def check_combinations(self) -> Self:
        if self.count is not None and self.until is not None:
            raise ValueError("give either count or until, not both")
        if self.weekdays and self.frequency != "weekly":
            raise ValueError("weekdays apply only to weekly events")
        return self


def build_rrule(recurrence: Recurrence, zone: ZoneInfo | None) -> str:
    """The rule for an event in `zone`, or for an all-day event when `zone` is None."""
    parts = [f"FREQ={recurrence.frequency.upper()}"]
    if recurrence.interval > 1:
        parts.append(f"INTERVAL={recurrence.interval}")
    if recurrence.weekdays:
        days = [day.value[:2].upper() for day in Weekday if day in recurrence.weekdays]
        parts.append(f"BYDAY={','.join(days)}")
    if recurrence.count is not None:
        parts.append(f"COUNT={recurrence.count}")
    if recurrence.until is not None:
        parts.append(f"UNTIL={_format_until(recurrence.until, zone)}")
    return "RRULE:" + ";".join(parts)


def _format_until(until: date, zone: ZoneInfo | None) -> str:
    # RFC 5545: a date for all-day events, otherwise a UTC date-time.
    if zone is None:
        return f"{until:%Y%m%d}"
    end_of_day = datetime.combine(until, time(23, 59, 59), tzinfo=zone)
    return f"{end_of_day.astimezone(UTC):%Y%m%dT%H%M%SZ}"
