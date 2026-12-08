from datetime import date
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.recurrence import Recurrence, build_rrule

NEW_YORK = ZoneInfo("America/New_York")


def rule(zone: ZoneInfo | None = None, **fields: Any) -> str:
    return build_rrule(Recurrence(**fields), zone)


@pytest.mark.parametrize("frequency", ["daily", "weekly", "monthly", "yearly"])
def test_each_frequency(frequency: str) -> None:
    assert rule(frequency=frequency) == f"RRULE:FREQ={frequency.upper()}"


def test_interval_weekdays_and_count() -> None:
    result = rule(frequency="weekly", interval=2, weekdays=["wednesday", "monday"], count=10)

    # Weekdays come out in calendar order, whatever order they arrived in.
    assert result == "RRULE:FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE;COUNT=10"


def test_repeated_weekdays_are_listed_once() -> None:
    assert rule(frequency="weekly", weekdays=["friday", "friday"]) == "RRULE:FREQ=WEEKLY;BYDAY=FR"


def test_until_for_an_all_day_event_is_a_date() -> None:
    result = rule(frequency="daily", until=date(2027, 1, 31))

    assert result == "RRULE:FREQ=DAILY;UNTIL=20270131"


@pytest.mark.parametrize(
    ("until", "expected"),
    [
        # The day before the clocks go forward: New York is UTC-5.
        (date(2027, 3, 13), "20270314T045959Z"),
        # The day they go forward: it ends at UTC-4.
        (date(2027, 3, 14), "20270315T035959Z"),
    ],
)
def test_until_for_a_timed_event_covers_the_whole_local_day_across_dst(
    until: date, expected: str
) -> None:
    result = rule(NEW_YORK, frequency="daily", until=until)

    assert result == f"RRULE:FREQ=DAILY;UNTIL={expected}"


@pytest.mark.parametrize(
    "fields",
    [
        {"frequency": "hourly"},
        {"frequency": "daily", "count": 5, "until": date(2027, 1, 1)},
        {"frequency": "daily", "count": 0},
        {"frequency": "daily", "count": 1000},
        {"frequency": "daily", "interval": 0},
        {"frequency": "monthly", "weekdays": ["monday"]},
        {"frequency": "weekly", "weekdays": ["funday"]},
        # No free-form rule text can be smuggled in.
        {"frequency": "daily", "rrule": "RRULE:FREQ=SECONDLY"},
    ],
)
def test_invalid_recurrence_is_rejected(fields: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Recurrence(**fields)
