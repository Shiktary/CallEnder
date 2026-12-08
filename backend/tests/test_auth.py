from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from joserfc.jwk import RSAKey
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.crypto import TokenCipher
from app.db import get_session
from app.main import create_app
from app.models import GoogleCredential, User, UserSession
from app.services.auth import hash_session_token
from tests.fake_google import CALENDAR_SCOPE, FakeGoogle
from tests.settings import make_settings

pytestmark = pytest.mark.anyio

ORIGIN = "http://localhost:3000"


@pytest.fixture
def settings() -> Settings:
    return make_settings()


@pytest.fixture
def google(settings: Settings) -> FakeGoogle:
    return FakeGoogle(settings.google_client_id)


def client_for(
    settings: Settings, google: FakeGoogle, db_session: AsyncSession
) -> httpx2.AsyncClient:
    app = create_app(settings, google_transport=google.transport)
    app.dependency_overrides[get_session] = lambda: db_session
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url=settings.app_origin)


@pytest.fixture
async def client(
    settings: Settings, google: FakeGoogle, db_session: AsyncSession
) -> AsyncIterator[httpx2.AsyncClient]:
    async with client_for(settings, google, db_session) as client:
        yield client


async def start_sign_in(client: httpx2.AsyncClient, google: FakeGoogle) -> dict[str, str]:
    response = await client.get("/api/auth/login")
    assert response.status_code == 302
    query = parse_qs(urlsplit(response.headers["location"]).query)
    params = {name: values[0] for name, values in query.items()}
    google.nonce = params["nonce"]
    google.code_challenge = params["code_challenge"]
    return params


async def sign_in(client: httpx2.AsyncClient, google: FakeGoogle) -> httpx2.Response:
    params = await start_sign_in(client, google)
    return await client.get(
        "/api/auth/callback", params={"code": "fake-code", "state": params["state"]}
    )


async def row_counts(db_session: AsyncSession) -> list[int | None]:
    return [
        await db_session.scalar(select(func.count()).select_from(model))
        for model in (User, GoogleCredential, UserSession)
    ]


def assert_rejected(response: httpx2.Response, reason: str) -> None:
    assert response.status_code == 303
    assert response.headers["location"] == f"{ORIGIN}/?auth_error={reason}"
    assert "ca_session=" not in response.headers.get("set-cookie", "")


async def test_login_sends_the_user_to_google_with_state_and_pkce(
    client: httpx2.AsyncClient, google: FakeGoogle
) -> None:
    params = await start_sign_in(client, google)

    assert params["state"]
    assert params["code_challenge_method"] == "S256"
    assert params["redirect_uri"] == f"{ORIGIN}/api/auth/callback"
    assert params["access_type"] == "offline"
    assert params["prompt"] == "consent"
    assert set(params["scope"].split()) == {"openid", "email", CALENDAR_SCOPE}


async def test_sign_in_stores_the_user_and_sets_a_session_cookie(
    client: httpx2.AsyncClient,
    google: FakeGoogle,
    settings: Settings,
    db_session: AsyncSession,
) -> None:
    response = await sign_in(client, google)

    assert response.status_code == 303
    assert response.headers["location"] == f"{ORIGIN}/"

    user = (await db_session.scalars(select(User))).one()
    assert (user.google_sub, user.email) == ("google-123", "tester@example.com")

    credential = (await db_session.scalars(select(GoogleCredential))).one()
    cipher = TokenCipher(settings.token_encryption_key)
    assert cipher.decrypt(credential.encrypted_refresh_token) == "fake-refresh-token"
    assert CALENDAR_SCOPE in credential.scopes.split()

    token = client.cookies["ca_session"]
    session = (await db_session.scalars(select(UserSession))).one()
    assert session.token_hash == hash_session_token(token) != token
    assert session.expires_at - datetime.now(UTC) > timedelta(days=6)

    cookie = next(
        value
        for value in response.headers.get_list("set-cookie")
        if value.startswith("ca_session=")
    ).lower()
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "secure" not in cookie


async def test_session_cookie_is_secure_on_https(db_session: AsyncSession) -> None:
    settings = make_settings(app_origin="https://app.example.com")
    google = FakeGoogle(settings.google_client_id)

    async with client_for(settings, google, db_session) as client:
        response = await sign_in(client, google)

    cookies = response.headers.get_list("set-cookie")
    assert all("secure" in cookie.lower() for cookie in cookies)


async def test_signing_in_again_updates_the_same_user(
    client: httpx2.AsyncClient,
    google: FakeGoogle,
    settings: Settings,
    db_session: AsyncSession,
) -> None:
    await sign_in(client, google)
    google.email = "second@example.com"
    google.refresh_token = "newer-refresh-token"
    await sign_in(client, google)

    assert await row_counts(db_session) == [1, 1, 2]
    db_session.expire_all()
    user = (await db_session.scalars(select(User))).one()
    assert user.email == "second@example.com"
    credential = (await db_session.scalars(select(GoogleCredential))).one()
    cipher = TokenCipher(settings.token_encryption_key)
    assert cipher.decrypt(credential.encrypted_refresh_token) == "newer-refresh-token"


async def test_wrong_state_is_rejected(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    await start_sign_in(client, google)

    response = await client.get(
        "/api/auth/callback", params={"code": "fake-code", "state": "forged"}
    )

    assert_rejected(response, "invalid_state")
    assert await row_counts(db_session) == [0, 0, 0]


async def test_callback_from_a_browser_that_did_not_start_sign_in_is_rejected(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> None:
    params = await start_sign_in(client, google)
    client.cookies.clear()

    response = await client.get(
        "/api/auth/callback", params={"code": "fake-code", "state": params["state"]}
    )

    assert_rejected(response, "invalid_state")
    assert await row_counts(db_session) == [0, 0, 0]


@pytest.mark.parametrize(
    ("attribute", "value", "reason"),
    [
        ("email", "stranger@example.com", "not_allowed"),
        ("email_verified", False, "not_allowed"),
        ("granted_scope", "openid email", "calendar_permission"),
        ("refresh_token", None, "sign_in_failed"),
        ("signing_key", RSAKey.generate_key(2048, parameters={"kid": "fake"}), "sign_in_failed"),
        ("nonce_override", "replayed", "sign_in_failed"),
    ],
)
async def test_unacceptable_sign_ins_store_nothing(
    client: httpx2.AsyncClient,
    google: FakeGoogle,
    db_session: AsyncSession,
    attribute: str,
    value: object,
    reason: str,
) -> None:
    params = await start_sign_in(client, google)
    if attribute == "nonce_override":
        google.nonce = str(value)
    else:
        setattr(google, attribute, value)

    response = await client.get(
        "/api/auth/callback", params={"code": "fake-code", "state": params["state"]}
    )

    assert_rejected(response, reason)
    assert await row_counts(db_session) == [0, 0, 0]


async def test_declining_consent_is_reported(
    client: httpx2.AsyncClient, google: FakeGoogle
) -> None:
    params = await start_sign_in(client, google)

    response = await client.get(
        "/api/auth/callback", params={"error": "access_denied", "state": params["state"]}
    )

    assert_rejected(response, "access_denied")
