"""The allowlist holds for as long as a session does, not only at sign-in.

A tester removed from ALLOWED_EMAILS must lose access on their next request, not when
their session expires up to 7 days later.
"""

from collections.abc import AsyncIterator

import httpx2
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import get_session
from app.main import create_app
from app.models import GoogleCredential, User, UserSession
from tests.fake_calendar import FakeCalendar
from tests.fake_google import FakeGoogle
from tests.fake_parser import FakeParser
from tests.settings import make_settings
from tests.signin import sign_in

pytestmark = pytest.mark.anyio

ORIGIN = {"Origin": "http://localhost:3000"}
ZONE = "Europe/Istanbul"
# The default test settings allow tester@example.com and Second@Example.com.
WITHOUT_TESTER = "Second@Example.com"


@pytest.fixture
def app(
    settings: Settings,
    google: FakeGoogle,
    fake_parser: FakeParser,
    fake_calendar: FakeCalendar,
    db_session: AsyncSession,
) -> FastAPI:
    app = create_app(
        settings,
        google_transport=google.transport,
        parser=fake_parser,
        calendar_transport=fake_calendar.transport,
    )
    app.dependency_overrides[get_session] = lambda: db_session
    return app


def new_client(app: FastAPI) -> httpx2.AsyncClient:
    """A separate browser: its own cookie jar against the same app."""
    transport = httpx2.ASGITransport(app=app)
    return httpx2.AsyncClient(transport=transport, base_url="http://localhost:3000")


@pytest.fixture
async def http(app: FastAPI) -> AsyncIterator[httpx2.AsyncClient]:
    async with new_client(app) as client:
        yield client


def allow_only(app: FastAPI, allowed_emails: str) -> None:
    """What editing .env and restarting the backend does, without the restart."""
    app.state.settings = make_settings(allowed_emails=allowed_emails)


async def sessions_of(db_session: AsyncSession, email: str) -> int | None:
    return await db_session.scalar(
        select(func.count())
        .select_from(UserSession)
        .join(User, User.id == UserSession.user_id)
        .where(User.email == email)
    )


async def test_a_removed_tester_is_signed_out_everywhere_on_the_next_request(
    app: FastAPI, http: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    await sign_in(http, google)
    async with new_client(app) as other_browser:
        await sign_in(other_browser, google)
        assert await sessions_of(db_session, "tester@example.com") == 2

        allow_only(app, WITHOUT_TESTER)
        response = await http.get("/api/auth/me")

        assert response.status_code == 401
        assert await sessions_of(db_session, "tester@example.com") == 0
        assert (await other_browser.get("/api/auth/me")).status_code == 401


async def test_a_removed_tester_cannot_parse(
    app: FastAPI, http: httpx2.AsyncClient, google: FakeGoogle, fake_parser: FakeParser
) -> None:
    await sign_in(http, google)
    allow_only(app, WITHOUT_TESTER)

    response = await http.post(
        "/api/drafts", json={"text": "dentist", "time_zone": ZONE}, headers=ORIGIN
    )

    assert response.status_code == 401
    assert fake_parser.calls == []


async def test_a_removed_tester_cannot_confirm(
    app: FastAPI, http: httpx2.AsyncClient, google: FakeGoogle, fake_calendar: FakeCalendar
) -> None:
    await sign_in(http, google)
    created = await http.post(
        "/api/drafts", json={"text": "dentist", "time_zone": ZONE}, headers=ORIGIN
    )
    allow_only(app, WITHOUT_TESTER)
    event = {
        "title": "Dentist",
        "start_date": "2026-12-11",
        "start_time": "14:00:00",
        "end_date": "2026-12-11",
        "end_time": "15:00:00",
        "time_zone": ZONE,
    }

    response = await http.post(
        f"/api/drafts/{created.json()['id']}/confirm", json=event, headers=ORIGIN
    )

    assert response.status_code == 401
    assert fake_calendar.insert_requests == []


async def test_removal_keeps_the_stored_google_credential(
    app: FastAPI, http: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    # Decision in PLAN.md T28: Google expires it within 7 days, and it is useless
    # without a session, so no Google call is added to every request.
    await sign_in(http, google)
    allow_only(app, WITHOUT_TESTER)

    await http.get("/api/auth/me")

    assert await db_session.scalar(select(func.count()).select_from(GoogleCredential)) == 1


async def test_other_users_stay_signed_in(
    app: FastAPI, http: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    await sign_in(http, google)
    google.sub, google.email = "google-456", "second@example.com"
    async with new_client(app) as second:
        await sign_in(second, google)
        allow_only(app, WITHOUT_TESTER)

        assert (await http.get("/api/auth/me")).status_code == 401
        assert (await second.get("/api/auth/me")).status_code == 200
        assert await sessions_of(db_session, "second@example.com") == 1


async def test_the_allowlist_ignores_letter_case(
    app: FastAPI, http: httpx2.AsyncClient, google: FakeGoogle
) -> None:
    google.email = "Tester@Example.com"
    await sign_in(http, google)
    allow_only(app, "TESTER@example.COM")

    response = await http.get("/api/auth/me")

    assert response.status_code == 200
