import json
import re
import uuid
from datetime import date, time
from typing import Any

import httpx2
import pytest

from app.drafts import ValidEvent
from app.integrations.google_calendar import (
    CalendarAccessError,
    CalendarEvent,
    CalendarRejectedError,
    CalendarUnavailableError,
    EventAlreadyExistsError,
    GoogleCalendar,
    build_event,
    event_id_for,
)
from app.recurrence import Recurrence, Weekday

pytestmark = pytest.mark.anyio

ZONE = "Europe/Istanbul"
DRAFT_ID = uuid.UUID("12345678-1234-5678-1234-567812345678")
EVENT_ID = event_id_for(DRAFT_ID)


def timed(**overrides: Any) -> ValidEvent:
    fields: dict[str, Any] = {
        "title": "Dentist",
        "start_date": date(2026, 12, 11),
        "start_time": time(14, 0),
        "end_date": date(2026, 12, 11),
        "end_time": time(15, 0),
        "time_zone": ZONE,
    }
    return ValidEvent(**{**fields, **overrides})


def all_day(**overrides: Any) -> ValidEvent:
    fields: dict[str, Any] = {
        "title": "Offsite",
        "all_day": True,
        "start_date": date(2026, 12, 14),
        "end_date": date(2026, 12, 14),
        "time_zone": ZONE,
    }
    return ValidEvent(**{**fields, **overrides})


def test_the_event_id_comes_from_the_draft_id_and_is_one_google_accepts() -> None:
    assert EVENT_ID == "12345678123456781234567812345678"
    assert re.fullmatch(r"[a-v0-9]{5,1024}", EVENT_ID)
    assert event_id_for(DRAFT_ID) == EVENT_ID
    assert event_id_for(uuid.uuid4()) != EVENT_ID


def test_a_timed_event_has_local_times_with_offset_and_zone() -> None:
    assert build_event(timed(), EVENT_ID) == {
        "id": EVENT_ID,
        "summary": "Dentist",
        "start": {"dateTime": "2026-12-11T14:00:00+03:00", "timeZone": ZONE},
        "end": {"dateTime": "2026-12-11T15:00:00+03:00", "timeZone": ZONE},
    }


def test_a_timed_event_may_end_on_a_later_day() -> None:
    payload = build_event(timed(end_date=date(2026, 12, 12), end_time=time(2, 0)), EVENT_ID)

    assert payload["end"]["dateTime"] == "2026-12-12T02:00:00+03:00"


def test_the_offset_follows_daylight_saving_time() -> None:
    summer = timed(
        time_zone="America/New_York",
        start_date=date(2026, 7, 1),
        end_date=date(2026, 7, 1),
    )
    winter = timed(
        time_zone="America/New_York",
        start_date=date(2026, 12, 1),
        end_date=date(2026, 12, 1),
    )

    assert build_event(summer, EVENT_ID)["start"]["dateTime"] == "2026-07-01T14:00:00-04:00"
    assert build_event(winter, EVENT_ID)["start"]["dateTime"] == "2026-12-01T14:00:00-05:00"


def test_a_time_that_happens_twice_takes_the_first_occurrence() -> None:
    event = timed(
        time_zone="America/New_York",
        start_date=date(2026, 11, 1),
        start_time=time(1, 30),
        end_date=date(2026, 11, 1),
        end_time=time(3, 0),
    )

    assert build_event(event, EVENT_ID)["start"]["dateTime"] == "2026-11-01T01:30:00-04:00"


def test_an_all_day_event_uses_dates_and_google_wants_the_day_after_as_the_end() -> None:
    payload = build_event(all_day(), EVENT_ID)

    assert payload["start"] == {"date": "2026-12-14"}
    assert payload["end"] == {"date": "2026-12-15"}


def test_a_multi_day_all_day_event_ends_the_day_after_its_last_day() -> None:
    payload = build_event(all_day(end_date=date(2026, 12, 31)), EVENT_ID)

    assert payload["end"] == {"date": "2027-01-01"}


def test_a_recurring_timed_event_carries_the_rule_and_a_time_zone() -> None:
    recurrence = Recurrence(frequency="weekly", weekdays=[Weekday.FRIDAY], count=4)
    event = timed(recurrence=recurrence)

    payload = build_event(event, EVENT_ID)

    assert payload["recurrence"] == [event.rrule] == ["RRULE:FREQ=WEEKLY;BYDAY=FR;COUNT=4"]
    assert payload["start"]["timeZone"] == payload["end"]["timeZone"] == ZONE


def test_a_recurring_all_day_event_ends_on_a_date() -> None:
    recurrence = Recurrence(frequency="daily", until=date(2026, 12, 20))

    payload = build_event(all_day(recurrence=recurrence), EVENT_ID)

    assert payload["recurrence"] == ["RRULE:FREQ=DAILY;UNTIL=20261220"]


def test_guests_become_attendees() -> None:
    payload = build_event(timed(guests=["a@example.com", "B@example.com"]), EVENT_ID)

    assert payload["attendees"] == [{"email": "a@example.com"}, {"email": "B@example.com"}]


def test_location_and_description_are_sent_only_when_present() -> None:
    plain = build_event(timed(), EVENT_ID)
    full = build_event(timed(location="Main St 5", description="Bring X-rays"), EVENT_ID)

    assert "location" not in plain and "description" not in plain
    assert "attendees" not in plain and "recurrence" not in plain
    assert full["location"] == "Main St 5"
    assert full["description"] == "Bring X-rays"


class Recorder:
    """A fake Calendar API that remembers the request and replies as told."""

    def __init__(self, response: httpx2.Response | Exception | None = None) -> None:
        self.response = response or httpx2.Response(
            200,
            json={
                "id": EVENT_ID,
                "htmlLink": "https://calendar.example/event?eid=abc",
                "organizer": {"email": "me@example.com", "self": True},
            },
        )
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def calendar(self) -> GoogleCalendar:
        return GoogleCalendar(transport=httpx2.MockTransport(self))


async def test_insert_posts_the_event_to_the_primary_calendar_and_returns_its_link() -> None:
    recorder = Recorder()

    created = await recorder.calendar().insert_event("access-token", timed(), EVENT_ID)

    (request,) = recorder.requests
    assert created == CalendarEvent(EVENT_ID, "https://calendar.example/event?eid=abc")
    assert request.method == "POST"
    assert request.url.path == "/calendar/v3/calendars/primary/events"
    assert request.headers["authorization"] == "Bearer access-token"
    assert json.loads(request.content) == build_event(timed(), EVENT_ID)


async def test_invitations_are_requested_only_when_there_are_guests() -> None:
    with_guests, without = Recorder(), Recorder()

    await with_guests.calendar().insert_event("t", timed(guests=["a@example.com"]), EVENT_ID)
    await without.calendar().insert_event("t", timed(), EVENT_ID)

    assert with_guests.requests[0].url.params["sendUpdates"] == "all"
    assert without.requests[0].url.params["sendUpdates"] == "none"


def google_error(
    status: int, reason: str, headers: dict[str, str] | None = None
) -> httpx2.Response:
    body = {"error": {"code": status, "errors": [{"reason": reason}], "message": "text"}}
    return httpx2.Response(status, json=body, headers=headers)


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (google_error(409, "duplicate"), EventAlreadyExistsError),
        (google_error(401, "authError"), CalendarAccessError),
        (google_error(403, "forbidden"), CalendarAccessError),
        (google_error(403, "insufficientPermissions"), CalendarAccessError),
        (google_error(403, "rateLimitExceeded"), CalendarUnavailableError),
        (google_error(403, "userRateLimitExceeded"), CalendarUnavailableError),
        (google_error(429, "rateLimitExceeded"), CalendarUnavailableError),
        (google_error(500, "backendError"), CalendarUnavailableError),
        (google_error(503, "backendError"), CalendarUnavailableError),
        (google_error(400, "invalid"), CalendarRejectedError),
        (google_error(404, "notFound"), CalendarRejectedError),
        (httpx2.Response(502, text="<html>bad gateway</html>"), CalendarUnavailableError),
        (httpx2.Response(403, text="not json"), CalendarAccessError),
        (httpx2.Response(200, json={"id": EVENT_ID}), CalendarUnavailableError),
        (httpx2.Response(200, text="not json"), CalendarUnavailableError),
    ],
)
async def test_google_errors_are_mapped(
    response: httpx2.Response, expected: type[Exception]
) -> None:
    with pytest.raises(expected):
        await Recorder(response).calendar().insert_event("t", timed(), EVENT_ID)


@pytest.mark.parametrize("failure", [httpx2.ConnectError("down"), httpx2.ReadTimeout("slow")])
async def test_a_network_failure_is_a_retryable_error(failure: Exception) -> None:
    with pytest.raises(CalendarUnavailableError):
        await Recorder(failure).calendar().insert_event("t", timed(), EVENT_ID)


async def test_errors_never_contain_the_token_or_the_event_text() -> None:
    event = timed(title="secret title", description="secret notes")
    response = google_error(400, "invalid")

    with pytest.raises(CalendarRejectedError) as raised:
        await Recorder(response).calendar().insert_event("secret-token", event, EVENT_ID)

    message = f"{raised.value!s}{raised.value!r}"
    assert "secret" not in message
    assert raised.value.__cause__ is None


async def test_get_event_returns_an_existing_event() -> None:
    recorder = Recorder()

    found = await recorder.calendar().get_event("access-token", EVENT_ID)

    (request,) = recorder.requests
    assert found == CalendarEvent(EVENT_ID, "https://calendar.example/event?eid=abc")
    assert request.method == "GET"
    assert request.url.path == f"/calendar/v3/calendars/primary/events/{EVENT_ID}"
    assert request.headers["authorization"] == "Bearer access-token"


@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (
            httpx2.Response(200, json={"id": EVENT_ID, "htmlLink": "x", "status": "cancelled"}),
            CalendarRejectedError,
        ),
        (google_error(404, "notFound"), CalendarRejectedError),
        (google_error(410, "deleted"), CalendarRejectedError),
        (google_error(401, "authError"), CalendarAccessError),
        (google_error(503, "backendError"), CalendarUnavailableError),
        (httpx2.Response(200, text="not json"), CalendarUnavailableError),
    ],
)
async def test_get_event_errors_are_mapped(
    response: httpx2.Response, expected: type[Exception]
) -> None:
    with pytest.raises(expected):
        await Recorder(response).calendar().get_event("t", EVENT_ID)


@pytest.mark.parametrize(
    "organizer",
    [
        {"organizer": {"email": "someone@example.com", "self": False}},
        {"organizer": {"email": "someone@example.com"}},  # Google's default for self is False
        {"organizer": {"email": "someone@example.com", "self": "true"}},
        {},
    ],
    ids=["someone-else", "self-missing", "self-not-a-boolean", "no-organizer"],
)
async def test_get_event_rejects_an_event_the_user_does_not_organize(
    organizer: dict[str, Any],
) -> None:
    """Someone else's event the user was invited to must not pass as the one we created."""
    response = httpx2.Response(200, json={"id": EVENT_ID, "htmlLink": "x", **organizer})

    with pytest.raises(CalendarRejectedError):
        await Recorder(response).calendar().get_event("t", EVENT_ID)


async def test_get_event_network_failure_is_a_retryable_error() -> None:
    with pytest.raises(CalendarUnavailableError):
        await Recorder(httpx2.ConnectError("down")).calendar().get_event("t", EVENT_ID)
