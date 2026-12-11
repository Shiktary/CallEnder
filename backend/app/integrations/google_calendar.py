"""Google Calendar API v3: create an event on the user's primary calendar.

Only a `ValidEvent` is accepted, so nothing unchecked reaches Google. Errors carry no
token, event text or Google message. The caller's own event ID makes a retry safe: a
second insert with the same ID is refused instead of creating a second event.
"""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx2

from app.drafts import ValidEvent

EVENTS_URL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"
TIMEOUT_SECONDS = 10
# 403 reasons that mean "slow down", not "you may not do this".
RATE_LIMIT_REASONS = frozenset(
    {"rateLimitExceeded", "userRateLimitExceeded", "quotaExceeded", "calendarUsageLimitsExceeded"}
)


class CalendarError(Exception):
    """Base class for every failure of a calendar call."""


class CalendarAccessError(CalendarError):
    """Google refused the access token or the permission: the user has to reconnect."""


class EventAlreadyExistsError(CalendarError):
    """An event with this ID exists. The earlier attempt probably succeeded."""


class CalendarUnavailableError(CalendarError):
    """Google was busy, slow or unreachable. The event may or may not have been created,
    so retry with the same event ID."""


class CalendarRejectedError(CalendarError):
    """Google rejected the event itself. Retrying the same event will not help."""


@dataclass(frozen=True)
class CalendarEvent:
    id: str
    html_link: str


def event_id_for(draft_id: uuid.UUID) -> str:
    """Google allows a-v and 0-9, 5 to 1024 characters; a UUID's hex digits qualify."""
    return draft_id.hex


def build_event(event: ValidEvent, event_id: str) -> dict[str, Any]:
    payload: dict[str, Any] = {"id": event_id, "summary": event.title}
    if event.location:
        payload["location"] = event.location
    if event.description:
        payload["description"] = event.description
    if event.all_day:
        # Our end date is the last day; Google's is the day after.
        payload["start"] = {"date": event.start_date.isoformat()}
        payload["end"] = {"date": (event.end_date + timedelta(days=1)).isoformat()}
    else:
        assert event.start_time is not None and event.end_time is not None
        zone = ZoneInfo(event.time_zone)
        start = datetime.combine(event.start_date, event.start_time, tzinfo=zone)
        end = datetime.combine(event.end_date, event.end_time, tzinfo=zone)
        # The offset settles a clock time that happens twice; the zone is needed for repeats.
        payload["start"] = {"dateTime": start.isoformat(), "timeZone": event.time_zone}
        payload["end"] = {"dateTime": end.isoformat(), "timeZone": event.time_zone}
    if event.rrule:
        payload["recurrence"] = [event.rrule]
    if event.guests:
        payload["attendees"] = [{"email": email} for email in event.guests]
    return payload


class GoogleCalendar:
    def __init__(self, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def insert_event(
        self, access_token: str, event: ValidEvent, event_id: str
    ) -> CalendarEvent:
        # Invitations go out only when there are guests, never as a side effect.
        params = {"sendUpdates": "all" if event.guests else "none"}
        try:
            async with httpx2.AsyncClient(
                transport=self._transport, timeout=TIMEOUT_SECONDS
            ) as client:
                response = await client.post(
                    EVENTS_URL,
                    params=params,
                    json=build_event(event, event_id),
                    headers={"Authorization": f"Bearer {access_token}"},
                )
        except httpx2.HTTPError:
            raise CalendarUnavailableError("Google Calendar could not be reached") from None
        if response.status_code == 200:
            return _parse_created(response)
        raise _map_error(response)

    async def get_event(self, access_token: str, event_id: str) -> CalendarEvent:
        """An event this app created earlier. A deleted (cancelled) one counts as rejected,
        so a user's deletion is never silently undone or reported as success. So does one
        the user does not organize: a copy of someone else's event with the same ID, such
        as an invitation, is not the event we were asked to create."""
        try:
            async with httpx2.AsyncClient(
                transport=self._transport, timeout=TIMEOUT_SECONDS
            ) as client:
                response = await client.get(
                    f"{EVENTS_URL}/{event_id}",
                    headers={"Authorization": f"Bearer {access_token}"},
                )
        except httpx2.HTTPError:
            raise CalendarUnavailableError("Google Calendar could not be reached") from None
        if response.status_code != 200:
            raise _map_error(response)
        found = _parse_created(response)
        if _status(response) == "cancelled":
            raise CalendarRejectedError("The event was deleted in Google Calendar")
        if not _organized_by_user(response):
            raise CalendarRejectedError("An event with this ID belongs to someone else")
        return found


def _parse_created(response: httpx2.Response) -> CalendarEvent:
    try:
        body = response.json()
        return CalendarEvent(id=str(body["id"]), html_link=str(body["htmlLink"]))
    except (ValueError, KeyError, TypeError):
        # The event exists but we cannot link to it; a retry will report that it exists.
        raise CalendarUnavailableError("Google Calendar gave an unusable answer") from None


def _status(response: httpx2.Response) -> str | None:
    try:
        status = response.json()["status"]
    except (ValueError, KeyError, TypeError):
        return None
    return status if isinstance(status, str) else None


def _organized_by_user(response: httpx2.Response) -> bool:
    # organizer.self: "Whether the organizer corresponds to the calendar on which this
    # copy of the event appears." Google's default is False, so missing counts as no.
    try:
        return response.json()["organizer"]["self"] is True
    except (ValueError, KeyError, TypeError):
        return False


def _map_error(response: httpx2.Response) -> CalendarError:
    status = response.status_code
    if status == 409:
        return EventAlreadyExistsError("An event with this ID already exists")
    if status == 401:
        return CalendarAccessError("Google refused the access token")
    if status == 403:
        if _reason(response) in RATE_LIMIT_REASONS:
            return CalendarUnavailableError("Google Calendar is rate limiting requests")
        return CalendarAccessError("Google refused the permission")
    if status == 429 or status >= 500:
        return CalendarUnavailableError(f"Google Calendar failed with status {status}")
    return CalendarRejectedError(f"Google Calendar rejected the event with status {status}")


def _reason(response: httpx2.Response) -> str | None:
    try:
        reason = response.json()["error"]["errors"][0]["reason"]
    except (ValueError, KeyError, IndexError, TypeError):
        return None
    return reason if isinstance(reason, str) else None
