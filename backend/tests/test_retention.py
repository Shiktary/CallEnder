"""Old data is deleted when someone signs in: expired sessions, and drafts after 7 days.

Drafts hold event titles, descriptions, places and guest addresses. The frontend never
reads a draft back by ID, and signing in again reloads the page, so no session can still
use a draft older than a session lasts (PLAN.md, T32).
"""

import uuid
from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SavedDraft, User, UserSession
from tests.fake_google import FakeGoogle
from tests.signin import sign_in

pytestmark = pytest.mark.anyio

NOW = datetime.now(UTC)


async def another_user(db_session: AsyncSession) -> uuid.UUID:
    """Someone else, so the clean-up is shown to cover every user, not only the signer."""
    user = User(google_sub="google-other", email="other@example.com")
    db_session.add(user)
    await db_session.flush()
    return user.id


async def add_session(db_session: AsyncSession, user_id: uuid.UUID, expires_at: datetime) -> str:
    token_hash = uuid.uuid4().hex * 2  # 64 characters, like a SHA-256 hex digest
    db_session.add(UserSession(user_id=user_id, token_hash=token_hash, expires_at=expires_at))
    await db_session.flush()
    return token_hash


async def add_draft(
    db_session: AsyncSession, user_id: uuid.UUID, age: timedelta, *, confirmed: bool = False
) -> uuid.UUID:
    draft = SavedDraft(
        user_id=user_id,
        draft={"title": "Dentist", "time_zone": "Europe/Istanbul"},
        assumptions=[],
        warnings=[],
        created_at=NOW - age,
        confirmed_at=NOW - age if confirmed else None,
        html_link="https://calendar.example/event/x" if confirmed else None,
    )
    db_session.add(draft)
    await db_session.flush()
    return draft.id


async def session_hashes(db_session: AsyncSession) -> set[str]:
    return set(await db_session.scalars(select(UserSession.token_hash)))


async def draft_ids(db_session: AsyncSession) -> set[uuid.UUID]:
    return set(await db_session.scalars(select(SavedDraft.id)))


async def test_signing_in_deletes_every_expired_session(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    other = await another_user(db_session)
    expired = await add_session(db_session, other, NOW - timedelta(minutes=1))
    current = await add_session(db_session, other, NOW + timedelta(days=3))

    await sign_in(client, google)

    remaining = await session_hashes(db_session)
    assert expired not in remaining
    assert current in remaining
    assert len(remaining) == 2  # the other user's current one and the new sign-in's


async def test_signing_in_deletes_drafts_older_than_seven_days(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    other = await another_user(db_session)
    old = await add_draft(db_session, other, timedelta(days=7, minutes=1))
    old_confirmed = await add_draft(db_session, other, timedelta(days=30), confirmed=True)
    recent = await add_draft(db_session, other, timedelta(days=6, hours=23))
    recent_confirmed = await add_draft(db_session, other, timedelta(hours=1), confirmed=True)

    await sign_in(client, google)

    assert await draft_ids(db_session) == {recent, recent_confirmed}
    assert old not in await draft_ids(db_session)
    assert old_confirmed not in await draft_ids(db_session)


async def test_a_refused_sign_in_deletes_nothing(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    other = await another_user(db_session)
    expired = await add_session(db_session, other, NOW - timedelta(minutes=1))
    old = await add_draft(db_session, other, timedelta(days=30))
    google.email = "stranger@example.com"

    response = await sign_in(client, google)

    assert response.headers["location"].endswith("auth_error=not_allowed")
    assert await session_hashes(db_session) == {expired}
    assert await draft_ids(db_session) == {old}
