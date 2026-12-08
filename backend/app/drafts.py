"""An event as the user reviews it, and the rules it must meet to be created.

Dates and times are wall-clock values in `time_zone`. The end date of an all-day
event is its last day (Google wants the day after; that is the Calendar client's job).
"""

from datetime import UTC, date, datetime, time
from typing import Self
from zoneinfo import ZoneInfo, available_timezones

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.recurrence import Recurrence, Weekday, build_rrule

# "localtime" means whatever the server is set to, which says nothing about the user.
TIME_ZONES = frozenset(available_timezones()) - {"localtime"}
MAX_GUESTS = 50


class EventDraft(BaseModel):
    """May be incomplete: what is unknown stays empty for the user to fill in."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str | None = None
    all_day: bool = False
    start_date: date | None = None
    start_time: time | None = None
    end_date: date | None = None
    end_time: time | None = None
    time_zone: str
    location: str | None = None
    description: str | None = None
    guests: list[str] = Field(default_factory=list)
    recurrence: Recurrence | None = None


class ValidEvent(EventDraft):
    """Complete and consistent. Only this may be sent to Google Calendar."""

    title: str = Field(min_length=1, max_length=300)
    start_date: date
    end_date: date
    location: str | None = Field(default=None, max_length=500)
    description: str | None = Field(default=None, max_length=8000)
    guests: list[EmailStr] = Field(default_factory=list, max_length=MAX_GUESTS)

    @field_validator("time_zone")
    @classmethod
    def require_known_zone(cls, value: str) -> str:
        if value not in TIME_ZONES:
            raise ValueError("unknown time zone")
        return value

    @field_validator("start_time", "end_time")
    @classmethod
    def require_wall_clock_time(cls, value: time | None) -> time | None:
        if value is not None and value.tzinfo is not None:
            raise ValueError("must not carry a UTC offset")
        return value

    @field_validator("guests")
    @classmethod
    def drop_duplicate_guests(cls, value: list[str]) -> list[str]:
        unique: dict[str, str] = {}
        for email in value:
            unique.setdefault(email.lower(), email)
        return list(unique.values())

    @model_validator(mode="after")
    def check_schedule(self) -> Self:
        if self.all_day:
            if self.start_time is not None or self.end_time is not None:
                raise ValueError("an all-day event has no start or end time")
            if self.end_date < self.start_date:
                raise ValueError("the event cannot end before it starts")
        else:
            if self.start_time is None or self.end_time is None:
                raise ValueError("a timed event needs a start and end time")
            start = self._instant(self.start_date, self.start_time)
            if self._instant(self.end_date, self.end_time) <= start:
                raise ValueError("the event must end after it starts")
        return self

    @model_validator(mode="after")
    def check_recurrence_fits(self) -> Self:
        recurrence = self.recurrence
        if recurrence is None:
            return self
        if recurrence.until is not None and recurrence.until < self.start_date:
            raise ValueError("the repetition ends before the first event")
        # Google counts the start date as an occurrence even if the rule excludes it.
        if recurrence.weekdays and Weekday.of(self.start_date) not in recurrence.weekdays:
            raise ValueError("the start date must fall on one of the repeating weekdays")
        return self

    @property
    def rrule(self) -> str | None:
        if self.recurrence is None:
            return None
        return build_rrule(self.recurrence, None if self.all_day else ZoneInfo(self.time_zone))

    def _instant(self, day: date, clock: time) -> datetime:
        """The UTC moment for a local date and time that exists in the time zone."""
        local = datetime.combine(day, clock, tzinfo=ZoneInfo(self.time_zone))
        instant = local.astimezone(UTC)
        # A time skipped when clocks go forward does not survive the round trip.
        if instant.astimezone(local.tzinfo).replace(tzinfo=None) != local.replace(tzinfo=None):
            raise ValueError(f"{clock:%H:%M} on {day} does not exist in {self.time_zone}")
        return instant
