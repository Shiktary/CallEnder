from datetime import date, time
from typing import Any

import pytest
from pydantic import ValidationError

from app.drafts import EventDraft, ValidEvent

# 2027-03-05 is a Friday.
TIMED: dict[str, Any] = {
    "title": "Lunch with Sam",
    "start_date": "2027-03-05",
    "start_time": "13:00",
    "end_date": "2027-03-05",
    "end_time": "14:00",
    "time_zone": "Europe/Istanbul",
}
ALL_DAY: dict[str, Any] = {
    "title": "Conference",
    "all_day": True,
    "start_date": "2027-03-05",
    "end_date": "2027-03-07",
    "time_zone": "Europe/Istanbul",
}


def timed(**overrides: Any) -> ValidEvent:
    return ValidEvent(**{**TIMED, **overrides})


def all_day(**overrides: Any) -> ValidEvent:
    return ValidEvent(**{**ALL_DAY, **overrides})


def rejection(base: dict[str, Any], **overrides: Any) -> str:
    with pytest.raises(ValidationError) as error:
        ValidEvent(**{**base, **overrides})
    return str(error.value)


def test_an_incomplete_draft_can_be_held_for_review() -> None:
    draft = EventDraft(time_zone="Europe/Istanbul", title="Dentist")

    assert draft.start_date is None
    assert draft.start_time is None
    assert draft.guests == []


def test_a_complete_timed_event() -> None:
    event = timed(location="Cafe Nero", description="Monthly catch-up")

    assert (event.start_date, event.start_time) == (date(2027, 3, 5), time(13, 0))
    assert (event.end_date, event.end_time) == (date(2027, 3, 5), time(14, 0))


def test_a_timed_event_may_end_on_a_later_day() -> None:
    timed(start_time="23:00", end_date="2027-03-06", end_time="01:00")


def test_a_complete_all_day_event_with_an_inclusive_end_date() -> None:
    assert all_day().end_date == date(2027, 3, 7)
    all_day(end_date="2027-03-05")


@pytest.mark.parametrize("field", ["title", "start_date", "end_date", "time_zone"])
def test_required_fields(field: str) -> None:
    assert field in rejection(TIMED, **{field: None})


def test_a_blank_title_is_rejected() -> None:
    assert "title" in rejection(TIMED, title="   ")


@pytest.mark.parametrize("field", ["start_time", "end_time"])
def test_a_timed_event_needs_both_times(field: str) -> None:
    assert "start and end time" in rejection(TIMED, **{field: None})


def test_an_all_day_event_has_no_times() -> None:
    assert "all-day" in rejection(ALL_DAY, start_time="09:00")


@pytest.mark.parametrize("end_time", ["13:00", "12:00"])
def test_a_timed_event_must_end_after_it_starts(end_time: str) -> None:
    assert "end after it starts" in rejection(TIMED, end_time=end_time)


def test_an_all_day_event_cannot_end_before_it_starts() -> None:
    assert "end before it starts" in rejection(ALL_DAY, end_date="2027-03-04")


def test_times_given_with_an_offset_are_rejected() -> None:
    # The time zone field is the only source of the offset.
    assert "start_time" in rejection(TIMED, start_time="13:00+05:00")


@pytest.mark.parametrize("zone", ["Asia/Calcutta", "Europe/Kiev", "UTC"])
def test_time_zone_names_that_browsers_send_are_accepted(zone: str) -> None:
    timed(time_zone=zone)


@pytest.mark.parametrize("zone", ["Mars/Olympus", "localtime", "../etc/passwd", "+03:00"])
def test_unknown_time_zones_are_rejected(zone: str) -> None:
    assert "time_zone" in rejection(TIMED, time_zone=zone)


@pytest.mark.parametrize("field", ["start", "end"])
def test_a_time_skipped_by_daylight_saving_is_rejected(field: str) -> None:
    # New York jumps from 02:00 to 03:00 on 2027-03-14.
    times = {"start_time": "01:00", "end_time": "04:00", f"{field}_time": "02:30"}

    message = rejection(
        TIMED,
        time_zone="America/New_York",
        start_date="2027-03-14",
        end_date="2027-03-14",
        **times,
    )

    assert "does not exist" in message


def test_a_time_repeated_by_daylight_saving_is_accepted() -> None:
    # New York repeats 01:00-02:00 on 2027-11-07.
    timed(
        time_zone="America/New_York",
        start_date="2027-11-07",
        start_time="01:30",
        end_date="2027-11-07",
        end_time="02:30",
    )


def test_guest_emails_are_validated_and_deduplicated() -> None:
    event = timed(guests=["sam@example.com", "Sam@Example.com", "alex@example.org"])

    assert event.guests == ["sam@example.com", "alex@example.org"]


@pytest.mark.parametrize("guest", ["sam", "sam@", "@example.com", "sam @example.com"])
def test_an_invalid_guest_email_is_rejected(guest: str) -> None:
    assert "guests" in rejection(TIMED, guests=[guest])


def test_too_many_guests_are_rejected() -> None:
    assert "guests" in rejection(TIMED, guests=[f"g{n}@example.com" for n in range(51)])


@pytest.mark.parametrize(
    ("field", "limit"), [("title", 300), ("location", 500), ("description", 8000)]
)
def test_text_length_limits(field: str, limit: int) -> None:
    timed(**{field: "x" * limit})
    assert field in rejection(TIMED, **{field: "x" * (limit + 1)})


def test_unknown_fields_are_rejected() -> None:
    assert "recurrence_rule" in rejection(TIMED, recurrence_rule="RRULE:FREQ=DAILY")


def test_a_recurring_event() -> None:
    event = timed(recurrence={"frequency": "weekly", "weekdays": ["friday"]})

    assert event.rrule == "RRULE:FREQ=WEEKLY;BYDAY=FR"


def test_a_single_event_has_no_rule() -> None:
    assert timed().rrule is None


def test_the_rule_uses_the_form_that_matches_the_event() -> None:
    recurrence = {"frequency": "daily", "until": "2027-03-10"}

    assert all_day(end_date="2027-03-05", recurrence=recurrence).rrule == (
        "RRULE:FREQ=DAILY;UNTIL=20270310"
    )
    # Istanbul is UTC+3.
    assert timed(recurrence=recurrence).rrule == "RRULE:FREQ=DAILY;UNTIL=20270310T205959Z"


def test_a_recurrence_cannot_end_before_the_event_starts() -> None:
    recurrence = {"frequency": "daily", "until": "2027-03-04"}

    assert "before the first event" in rejection(TIMED, recurrence=recurrence)


def test_a_weekly_event_must_start_on_one_of_its_weekdays() -> None:
    # Google would otherwise add an extra Friday occurrence nobody asked for.
    recurrence = {"frequency": "weekly", "weekdays": ["monday"]}

    assert "weekdays" in rejection(TIMED, recurrence=recurrence)
