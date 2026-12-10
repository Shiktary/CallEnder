from datetime import UTC, datetime, timedelta

import httpx2
import pytest
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import GoogleCredential, UserSession
from tests.fake_google import FakeGoogle
from tests.signin import sign_in

pytestmark = pytest.mark.anyio

ORIGIN = "http://localhost:3000"
SAME_ORIGIN = {"Origin": ORIGIN}


async def session_count(db_session: AsyncSession) -> int | None:
    return await db_session.scalar(select(func.count()).select_from(UserSession))


async def me_with_token(client: httpx2.AsyncClient, token: str) -> httpx2.Response:
    """Replay a cookie value, as someone who kept a copy of it would."""
    client.cookies.clear()
    return await client.get("/api/auth/me", headers={"Cookie": f"ca_session={token}"})


async def test_me_describes_the_signed_in_user(
    client: httpx2.AsyncClient, google: FakeGoogle
) -> None:
    await sign_in(client, google)

    response = await client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json() == {"email": "tester@example.com", "google_connected": True}


async def test_me_reports_a_missing_google_connection(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    await sign_in(client, google)
    await db_session.execute(delete(GoogleCredential))

    response = await client.get("/api/auth/me")

    assert response.json()["google_connected"] is False


async def test_me_without_a_cookie_is_unauthorized(client: httpx2.AsyncClient) -> None:
    response = await client.get("/api/auth/me")

    assert response.status_code == 401


async def test_an_unknown_token_is_unauthorized(
    client: httpx2.AsyncClient, google: FakeGoogle
) -> None:
    await sign_in(client, google)

    response = await me_with_token(client, "not-a-real-token")

    assert response.status_code == 401


async def test_an_expired_session_is_unauthorized(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    await sign_in(client, google)
    await db_session.execute(
        update(UserSession).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )

    response = await client.get("/api/auth/me")

    assert response.status_code == 401


async def test_logout_ends_the_session_and_clears_the_cookie(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    await sign_in(client, google)
    token = client.cookies["ca_session"]

    response = await client.post("/api/auth/logout", headers=SAME_ORIGIN)

    assert response.status_code == 204
    assert "ca_session" not in client.cookies
    assert await session_count(db_session) == 0
    assert (await me_with_token(client, token)).status_code == 401


async def test_logout_leaves_other_browsers_signed_in(
    client: httpx2.AsyncClient, google: FakeGoogle
) -> None:
    await sign_in(client, google)
    other_browser = client.cookies["ca_session"]
    client.cookies.clear()
    await sign_in(client, google)

    await client.post("/api/auth/logout", headers=SAME_ORIGIN)

    assert (await me_with_token(client, other_browser)).status_code == 200


async def test_logout_without_a_session_succeeds(client: httpx2.AsyncClient) -> None:
    response = await client.post("/api/auth/logout", headers=SAME_ORIGIN)

    assert response.status_code == 204


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "http://localhost:3001"},
        {"Origin": f"{ORIGIN}.evil.example"},
        {"Origin": "null"},
        {},
    ],
)
async def test_logout_from_another_origin_is_forbidden(
    client: httpx2.AsyncClient,
    google: FakeGoogle,
    db_session: AsyncSession,
    headers: dict[str, str],
) -> None:
    await sign_in(client, google)

    response = await client.post("/api/auth/logout", headers=headers)

    assert response.status_code == 403
    assert await session_count(db_session) == 1


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE"])
async def test_the_origin_check_covers_every_state_changing_request(
    client: httpx2.AsyncClient, method: str
) -> None:
    # A route without any protection of its own, so future routes are covered too.
    response = await client.request(
        method, "/api/health", headers={"Origin": "https://evil.example"}
    )

    assert response.status_code == 403


async def test_logout_all_ends_every_session_of_the_user(
    client: httpx2.AsyncClient, google: FakeGoogle
) -> None:
    await sign_in(client, google)
    other_browser = client.cookies["ca_session"]
    client.cookies.clear()
    await sign_in(client, google)
    this_browser = client.cookies["ca_session"]

    response = await client.post("/api/auth/logout-all", headers=SAME_ORIGIN)

    assert response.status_code == 204
    assert "ca_session" not in client.cookies
    assert (await me_with_token(client, this_browser)).status_code == 401
    assert (await me_with_token(client, other_browser)).status_code == 401


async def test_logout_all_leaves_other_users_signed_in(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    await sign_in(client, google)
    someone_else = client.cookies["ca_session"]
    client.cookies.clear()
    google.sub, google.email = "google-456", "second@example.com"
    await sign_in(client, google)

    await client.post("/api/auth/logout-all", headers=SAME_ORIGIN)

    assert (await me_with_token(client, someone_else)).status_code == 200
    assert await session_count(db_session) == 1


async def test_logout_all_keeps_the_google_connection(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    await sign_in(client, google)

    await client.post("/api/auth/logout-all", headers=SAME_ORIGIN)

    assert await db_session.scalar(select(func.count()).select_from(GoogleCredential)) == 1


async def test_logout_all_needs_a_session(client: httpx2.AsyncClient) -> None:
    response = await client.post("/api/auth/logout-all", headers=SAME_ORIGIN)

    assert response.status_code == 401


async def test_logout_all_from_another_origin_is_forbidden(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    await sign_in(client, google)

    response = await client.post("/api/auth/logout-all", headers={"Origin": "https://evil.example"})

    assert response.status_code == 403
    assert await session_count(db_session) == 1
