import asyncio
import json
import logging
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import date, time
from typing import Any

import httpx2
import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.drafts import ValidEvent
from app.integrations.google_calendar import event_id_for
from app.main import create_app
from app.models import SavedDraft, User
from tests.fake_calendar import FakeCalendar
from tests.fake_google import FakeGoogle
from tests.fake_parser import FakeParser
from tests.settings import make_settings
from tests.signin import client_for, sign_in

pytestmark = pytest.mark.anyio

ORIGIN = {"Origin": "http://localhost:3000"}
ZONE = "Europe/Istanbul"


def edited(**overrides: Any) -> dict[str, Any]:
    fields: dict[str, Any] = {
        "title": "Dentist (moved)",
        "start_date": date(2026, 12, 11),
        "start_time": time(14, 0),
        "end_date": date(2026, 12, 11),
        "end_time": time(15, 0),
        "time_zone": ZONE,
    }
    return ValidEvent(**{**fields, **overrides}).model_dump(mode="json")


async def new_draft(client: httpx2.AsyncClient) -> str:
    response = await client.post(
        "/api/drafts", json={"text": "dentist", "time_zone": ZONE}, headers=ORIGIN
    )
    assert response.status_code == 201
    draft_id: str = response.json()["id"]
    return draft_id


async def confirm(
    client: httpx2.AsyncClient, draft_id: str, body: dict[str, Any] | None = None
) -> httpx2.Response:
    return await client.post(
        f"/api/drafts/{draft_id}/confirm", json=body or edited(), headers=ORIGIN
    )


@pytest.fixture
async def signed_in(client: httpx2.AsyncClient, google: FakeGoogle) -> httpx2.AsyncClient:
    await sign_in(client, google)
    return client


async def stored(db_session: AsyncSession, draft_id: str) -> SavedDraft:
    saved = await db_session.get(SavedDraft, uuid.UUID(draft_id), populate_existing=True)
    assert saved is not None
    return saved


async def test_parsing_alone_never_writes_to_the_calendar(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar
) -> None:
    await new_draft(signed_in)

    assert fake_calendar.insert_requests == []


async def test_confirming_creates_the_edited_event_and_stores_the_result(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar, db_session: AsyncSession
) -> None:
    draft_id = await new_draft(signed_in)

    response = await confirm(signed_in, draft_id)

    assert response.status_code == 200
    event_id = event_id_for(uuid.UUID(draft_id))
    assert response.json() == {
        "id": draft_id,
        "draft": edited(),
        "html_link": f"https://calendar.example/event/{event_id}",
        "invited": [],
    }
    (request,) = fake_calendar.insert_requests
    assert request.headers["authorization"] == "Bearer fresh-access-token"
    sent = json.loads(request.content)
    assert sent["id"] == event_id
    assert sent["summary"] == "Dentist (moved)"
    saved = await stored(db_session, draft_id)
    assert saved.html_link == response.json()["html_link"]
    assert saved.confirmed_at is not None
    assert saved.draft == edited()
    fetched = await signed_in.get(f"/api/drafts/{draft_id}")
    assert fetched.json()["html_link"] == response.json()["html_link"]


async def test_every_invitation_recipient_is_returned_and_invitations_are_requested(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar
) -> None:
    draft_id = await new_draft(signed_in)

    response = await confirm(signed_in, draft_id, edited(guests=["a@example.com", "b@example.com"]))

    assert response.json()["invited"] == ["a@example.com", "b@example.com"]
    assert fake_calendar.insert_requests[0].url.params["sendUpdates"] == "all"


async def test_repeating_a_confirm_returns_the_same_event_without_creating_another(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar
) -> None:
    draft_id = await new_draft(signed_in)

    first = await confirm(signed_in, draft_id)
    second = await confirm(signed_in, draft_id, edited(title="Something else"))

    assert second.status_code == 200
    assert second.json() == first.json()
    assert len(fake_calendar.insert_requests) == 1
    assert len(fake_calendar.events) == 1


@pytest.fixture
async def committed_client(
    database_url: str, google: FakeGoogle, fake_parser: FakeParser, fake_calendar: FakeCalendar
) -> AsyncIterator[httpx2.AsyncClient]:
    """The app on its own database connections, as in production, so requests can overlap."""
    app = create_app(
        make_settings(database_url=database_url),
        google_transport=google.transport,
        parser=fake_parser,
        calendar_transport=fake_calendar.transport,
    )
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://localhost:3000") as client:
        yield client
    await app.state.engine.dispose()
    cleanup = create_async_engine(database_url, poolclass=NullPool)
    async with cleanup.begin() as connection:
        await connection.execute(delete(User))  # drafts, sessions and credentials cascade
    await cleanup.dispose()


async def test_concurrent_confirms_create_one_event(
    committed_client: httpx2.AsyncClient, google: FakeGoogle, fake_calendar: FakeCalendar
) -> None:
    await sign_in(committed_client, google)
    draft_id = await new_draft(committed_client)
    fake_calendar.delay = 0.3  # long enough for every request to be waiting on the draft

    responses = await asyncio.gather(*(confirm(committed_client, draft_id) for _ in range(4)))

    # One request creates the event; the others are told it is under way instead of
    # waiting for it while each holds a database connection.
    assert sorted(response.status_code for response in responses) == [200, 409, 409, 409]
    busy = [response.json() for response in responses if response.status_code == 409]
    assert all(body["detail"]["code"] == "confirm_in_progress" for body in busy)
    assert len(fake_calendar.insert_requests) == 1
    assert len(fake_calendar.events) == 1
    (created,) = [response for response in responses if response.status_code == 200]
    retry = await confirm(committed_client, draft_id)
    assert retry.status_code == 200
    assert retry.json()["html_link"] == created.json()["html_link"]


@asynccontextmanager
async def row_locked_elsewhere(database_url: str, draft_id: str) -> AsyncIterator[None]:
    """Another transaction holds the draft's row lock, as a confirm in progress does."""
    engine = create_async_engine(database_url, poolclass=NullPool)
    async with engine.connect() as connection, connection.begin():
        await connection.execute(
            select(SavedDraft.id).where(SavedDraft.id == uuid.UUID(draft_id)).with_for_update()
        )
        yield
    await engine.dispose()


async def test_a_confirm_does_not_wait_for_a_draft_that_is_being_confirmed(
    committed_client: httpx2.AsyncClient,
    google: FakeGoogle,
    fake_calendar: FakeCalendar,
    database_url: str,
) -> None:
    await sign_in(committed_client, google)
    draft_id = await new_draft(committed_client)

    async with row_locked_elsewhere(database_url, draft_id):
        # Waiting on the lock would never end while it is held here: time out instead.
        response = await asyncio.wait_for(confirm(committed_client, draft_id), timeout=5)

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "confirm_in_progress"
        assert fake_calendar.insert_requests == []

    after = await confirm(committed_client, draft_id)
    assert after.status_code == 200
    assert len(fake_calendar.events) == 1


async def test_another_users_draft_being_confirmed_is_still_not_found(
    committed_client: httpx2.AsyncClient,
    google: FakeGoogle,
    database_url: str,
) -> None:
    # The lock must not reveal that a draft exists: only the owner's rows are locked.
    await sign_in(committed_client, google)
    draft_id = await new_draft(committed_client)
    committed_client.cookies.clear()
    google.sub, google.email = "google-456", "second@example.com"
    await sign_in(committed_client, google)

    async with row_locked_elsewhere(database_url, draft_id):
        response = await asyncio.wait_for(confirm(committed_client, draft_id), timeout=5)

    assert response.status_code == 404


async def test_a_lost_response_is_recovered_on_retry_without_a_second_event(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar
) -> None:
    draft_id = await new_draft(signed_in)
    fake_calendar.lose_next_response = True

    first = await confirm(signed_in, draft_id)
    retry = await confirm(signed_in, draft_id)

    assert first.status_code == 503
    assert retry.status_code == 200
    assert retry.json()["html_link"].endswith(event_id_for(uuid.UUID(draft_id)))
    assert len(fake_calendar.insert_requests) == 2
    assert len(fake_calendar.events) == 1


@pytest.mark.parametrize(
    ("failure", "status"),
    [
        (httpx2.Response(500, json={"error": {"errors": [{"reason": "backendError"}]}}), 503),
        (httpx2.Response(403, json={"error": {"errors": [{"reason": "rateLimitExceeded"}]}}), 503),
        (httpx2.ConnectError("down"), 503),
        (httpx2.Response(400, json={"error": {"errors": [{"reason": "invalid"}]}}), 502),
    ],
)
async def test_a_failed_insert_leaves_the_draft_editable_and_retryable(
    signed_in: httpx2.AsyncClient,
    fake_calendar: FakeCalendar,
    db_session: AsyncSession,
    failure: httpx2.Response | Exception,
    status: int,
) -> None:
    draft_id = await new_draft(signed_in)
    before = (await stored(db_session, draft_id)).draft
    fake_calendar.failures = [failure]

    failed = await confirm(signed_in, draft_id)

    assert failed.status_code == status
    saved = await stored(db_session, draft_id)
    assert saved.html_link is None and saved.confirmed_at is None
    assert saved.draft == before
    assert (await confirm(signed_in, draft_id)).status_code == 200
    assert len(fake_calendar.events) == 1


async def test_google_refusing_the_permission_asks_the_user_to_reconnect(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar, db_session: AsyncSession
) -> None:
    draft_id = await new_draft(signed_in)
    fake_calendar.failures = [
        httpx2.Response(401, json={"error": {"errors": [{"reason": "authError"}]}})
    ]

    response = await confirm(signed_in, draft_id)

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "reconnect_required"
    assert (await stored(db_session, draft_id)).html_link is None


async def test_a_revoked_google_connection_asks_the_user_to_reconnect(
    signed_in: httpx2.AsyncClient, google: FakeGoogle, fake_calendar: FakeCalendar
) -> None:
    draft_id = await new_draft(signed_in)
    google.refresh_token_is_valid = False

    response = await confirm(signed_in, draft_id)

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "reconnect_required"
    assert fake_calendar.insert_requests == []


async def test_google_being_unreachable_for_a_token_is_a_retryable_error(
    signed_in: httpx2.AsyncClient, google: FakeGoogle, fake_calendar: FakeCalendar
) -> None:
    draft_id = await new_draft(signed_in)
    google.unreachable = True

    response = await confirm(signed_in, draft_id)

    assert response.status_code == 503
    assert fake_calendar.insert_requests == []


async def test_an_event_deleted_in_google_after_a_lost_response_is_not_recreated(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar
) -> None:
    draft_id = await new_draft(signed_in)
    fake_calendar.events[event_id_for(uuid.UUID(draft_id))] = {"status": "cancelled"}

    response = await confirm(signed_in, draft_id)

    assert response.status_code == 502
    assert len(fake_calendar.events) == 1


async def test_someone_elses_event_with_the_drafts_id_is_not_taken_as_ours(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar, db_session: AsyncSession
) -> None:
    # An invitation to an event someone else made with this ID, already in the calendar.
    draft_id = await new_draft(signed_in)
    event_id = event_id_for(uuid.UUID(draft_id))
    fake_calendar.events[event_id] = {"status": "confirmed", "organizer_self": False}

    response = await confirm(signed_in, draft_id)

    assert response.status_code == 502
    saved = await stored(db_session, draft_id)
    assert saved.html_link is None and saved.confirmed_at is None
    assert fake_calendar.events[event_id]["organizer_self"] is False


async def test_another_users_draft_cannot_be_confirmed(
    signed_in: httpx2.AsyncClient,
    google: FakeGoogle,
    db_session: AsyncSession,
    fake_calendar: FakeCalendar,
) -> None:
    draft_id = await new_draft(signed_in)
    google.sub, google.email = "google-456", "second@example.com"
    async with client_for(
        make_settings(), google, db_session, FakeParser(), calendar=fake_calendar
    ) as other:
        await sign_in(other, google)

        response = await confirm(other, draft_id)

    assert response.status_code == 404
    assert fake_calendar.insert_requests == []
    assert (await stored(db_session, draft_id)).html_link is None


async def test_a_missing_draft_is_not_found(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar
) -> None:
    response = await confirm(signed_in, str(uuid.uuid4()))

    assert response.status_code == 404
    assert fake_calendar.insert_requests == []


async def test_confirming_requires_sign_in(
    client: httpx2.AsyncClient, fake_calendar: FakeCalendar
) -> None:
    response = await confirm(client, str(uuid.uuid4()))

    assert response.status_code == 401
    assert fake_calendar.insert_requests == []


async def test_a_foreign_origin_is_refused(
    signed_in: httpx2.AsyncClient, fake_calendar: FakeCalendar
) -> None:
    draft_id = await new_draft(signed_in)

    response = await signed_in.post(
        f"/api/drafts/{draft_id}/confirm", json=edited(), headers={"Origin": "https://evil.example"}
    )

    assert response.status_code == 403
    assert fake_calendar.insert_requests == []


@pytest.mark.parametrize(
    "body",
    [
        edited() | {"title": ""},
        edited() | {"title": None},
        edited() | {"end_time": "13:00:00"},
        edited() | {"end_time": None},
        edited() | {"start_date": None},
        edited() | {"guests": ["not-an-email"]},
        edited() | {"time_zone": "Mars/Olympus"},
        edited() | {"surprise": 1},
        edited() | {"all_day": True},
        edited() | {"recurrence": {"frequency": "weekly", "weekdays": ["monday"]}},
    ],
)
async def test_an_invalid_edit_is_refused_and_nothing_is_created(
    signed_in: httpx2.AsyncClient,
    fake_calendar: FakeCalendar,
    db_session: AsyncSession,
    body: dict[str, Any],
) -> None:
    draft_id = await new_draft(signed_in)

    response = await confirm(signed_in, draft_id, body)

    assert response.status_code == 422
    assert fake_calendar.insert_requests == []
    assert (await stored(db_session, draft_id)).html_link is None


async def test_failures_do_not_log_event_text_or_tokens(
    signed_in: httpx2.AsyncClient,
    fake_calendar: FakeCalendar,
    caplog: pytest.LogCaptureFixture,
) -> None:
    draft_id = await new_draft(signed_in)
    fake_calendar.failures = [httpx2.Response(500), httpx2.Response(400)]
    body = edited(title="secret title", description="secret notes", guests=["a@example.com"])

    with caplog.at_level(logging.DEBUG):
        await confirm(signed_in, draft_id, body)
        await confirm(signed_in, draft_id, body)

    assert "secret" not in caplog.text
    assert "a@example.com" not in caplog.text
    assert "fresh-access-token" not in caplog.text


async def test_no_extra_drafts_or_events_are_created_by_confirming(
    signed_in: httpx2.AsyncClient, db_session: AsyncSession
) -> None:
    draft_id = await new_draft(signed_in)
    await confirm(signed_in, draft_id)

    assert await db_session.scalar(select(func.count()).select_from(SavedDraft)) == 1
