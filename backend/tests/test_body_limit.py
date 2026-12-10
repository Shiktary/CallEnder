"""Request bodies have a size limit, enforced before anything else reads them.

Without it, FastAPI reads and parses a body of any size before `require_user` runs,
so a caller without a session could make the backend hold a huge body in memory.
"""

import json
from collections.abc import AsyncIterator, Iterator
from datetime import date, time
from typing import Any

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import get_session
from app.drafts import MAX_GUESTS
from app.main import create_app
from tests.fake_calendar import FakeCalendar
from tests.fake_google import FakeGoogle
from tests.fake_parser import FakeParser
from tests.signin import sign_in

pytestmark = pytest.mark.anyio

ORIGIN = {"Origin": "http://localhost:3000", "Content-Type": "application/json"}
ZONE = "Europe/Istanbul"
# The limit is a stated number, so a test catches it being raised by accident.
LIMIT = 256 * 1024


class RecordingSessions:
    """Stands in for `get_session` and counts how often the database was asked for."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.uses = 0

    def __call__(self) -> Iterator[AsyncSession]:
        self.uses += 1
        yield self.session


@pytest.fixture
def sessions(db_session: AsyncSession) -> RecordingSessions:
    return RecordingSessions(db_session)


@pytest.fixture
def app(
    settings: Settings,
    google: FakeGoogle,
    fake_parser: FakeParser,
    fake_calendar: FakeCalendar,
    sessions: RecordingSessions,
) -> FastAPI:
    app = create_app(
        settings,
        google_transport=google.transport,
        parser=fake_parser,
        calendar_transport=fake_calendar.transport,
    )
    app.dependency_overrides[get_session] = sessions
    return app


@pytest.fixture
async def http(app: FastAPI, settings: Settings) -> AsyncIterator[httpx2.AsyncClient]:
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url=settings.app_origin) as client:
        yield client


def draft_body_of_size(size: int) -> bytes:
    """A well-formed draft request padded with JSON whitespace to exactly `size` bytes."""
    core = json.dumps({"text": "dentist friday 2pm", "time_zone": ZONE}).encode()
    return core[:-1] + b" " * (size - len(core)) + b"}"


async def in_chunks(body: bytes, chunk: int = 16 * 1024) -> AsyncIterator[bytes]:
    for start in range(0, len(body), chunk):
        yield body[start : start + chunk]


async def test_an_oversized_body_is_refused_without_reading_the_database(
    http: httpx2.AsyncClient, sessions: RecordingSessions, fake_parser: FakeParser
) -> None:
    body = draft_body_of_size(LIMIT + 1)

    response = await http.post("/api/drafts", content=body, headers=ORIGIN)

    assert response.status_code == 413
    assert sessions.uses == 0
    assert fake_parser.calls == []


async def test_an_oversized_chunked_body_is_refused(
    http: httpx2.AsyncClient, sessions: RecordingSessions, fake_parser: FakeParser
) -> None:
    # No Content-Length: the limit must count the bytes that actually arrive.
    response = await http.post(
        "/api/drafts", content=in_chunks(draft_body_of_size(LIMIT + 1)), headers=ORIGIN
    )

    assert "content-length" not in response.request.headers
    assert response.status_code == 413
    assert sessions.uses == 0
    assert fake_parser.calls == []


async def test_a_signed_in_user_cannot_send_an_oversized_body_either(
    http: httpx2.AsyncClient, google: FakeGoogle, fake_parser: FakeParser
) -> None:
    await sign_in(http, google)

    response = await http.post("/api/drafts", content=draft_body_of_size(LIMIT + 1), headers=ORIGIN)

    assert response.status_code == 413
    assert fake_parser.calls == []


async def test_a_body_at_the_limit_is_not_refused_for_its_size(
    http: httpx2.AsyncClient, google: FakeGoogle, fake_parser: FakeParser
) -> None:
    await sign_in(http, google)

    response = await http.post("/api/drafts", content=draft_body_of_size(LIMIT), headers=ORIGIN)

    assert response.status_code == 201
    assert len(fake_parser.calls) == 1


def largest_valid_event() -> dict[str, Any]:
    """Every text field at its maximum, in characters JSON must escape as surrogate pairs."""
    emoji = "\U0001f600"
    domain = "b" * 63 + "." + "c" * 63 + "." + "d" * 57 + ".com"
    return {
        "title": emoji * 300,
        "all_day": False,
        "start_date": date(2026, 12, 14).isoformat(),
        "start_time": time(9, 0).isoformat(),
        "end_date": date(2026, 12, 14).isoformat(),
        "end_time": time(10, 0).isoformat(),
        "time_zone": ZONE,
        "location": emoji * 500,
        "description": emoji * 8000,
        "guests": [f"{n:02d}{'a' * 62}@{domain}" for n in range(MAX_GUESTS)],
        "recurrence": {
            "frequency": "weekly",
            "interval": 99,
            "weekdays": ["monday", "tuesday", "wednesday", "thursday", "friday"],
            "count": 730,
        },
    }


async def test_the_largest_valid_confirm_body_is_accepted(
    http: httpx2.AsyncClient, google: FakeGoogle, fake_calendar: FakeCalendar
) -> None:
    await sign_in(http, google)
    created = await http.post(
        "/api/drafts", json={"text": "standup", "time_zone": ZONE}, headers=ORIGIN
    )
    # ensure_ascii writes each emoji as a 12-byte surrogate pair, the longest encoding.
    body = json.dumps(largest_valid_event(), ensure_ascii=True).encode()
    assert len(body) > 64 * 1024  # a tighter limit would have refused a real request

    response = await http.post(
        f"/api/drafts/{created.json()['id']}/confirm", content=body, headers=ORIGIN
    )

    assert response.status_code == 200
    assert len(fake_calendar.events) == 1


async def test_an_oversized_confirm_body_never_reaches_the_calendar(
    http: httpx2.AsyncClient, google: FakeGoogle, fake_calendar: FakeCalendar
) -> None:
    await sign_in(http, google)
    created = await http.post(
        "/api/drafts", json={"text": "standup", "time_zone": ZONE}, headers=ORIGIN
    )
    body = json.dumps(largest_valid_event()).encode()
    padded = body[:-1] + b" " * (LIMIT + 1 - len(body)) + b"}"

    response = await http.post(
        f"/api/drafts/{created.json()['id']}/confirm", content=padded, headers=ORIGIN
    )

    assert response.status_code == 413
    assert fake_calendar.insert_requests == []
