import uuid

import httpx2
import pytest
from cryptography.fernet import Fernet
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.crypto import TokenCipher
from app.integrations.google_oauth import (
    GoogleOAuth,
    GoogleUnavailableError,
    RefreshTokenRejectedError,
)
from app.models import GoogleCredential, User
from app.services.google_connection import ReconnectRequiredError, get_access_token
from tests.fake_google import FakeGoogle
from tests.signin import sign_in

pytestmark = pytest.mark.anyio

SAME_ORIGIN = {"Origin": "http://localhost:3000"}

OUTAGES = [
    (500, {"error": "internal_failure"}),
    (503, {}),
    (401, {"error": "invalid_client"}),
]


@pytest.fixture
async def user_id(
    client: httpx2.AsyncClient, google: FakeGoogle, db_session: AsyncSession
) -> uuid.UUID:
    """A signed-in, connected user."""
    await sign_in(client, google)
    return (await db_session.scalars(select(User.id))).one()


@pytest.fixture
def oauth(settings: Settings, google: FakeGoogle) -> GoogleOAuth:
    return GoogleOAuth(settings, transport=google.transport)


@pytest.fixture
def cipher(settings: Settings) -> TokenCipher:
    return TokenCipher(settings.token_encryption_key)


async def stored_credentials(db_session: AsyncSession) -> list[uuid.UUID]:
    return list(await db_session.scalars(select(GoogleCredential.user_id)))


async def corrupt_stored_token(db_session: AsyncSession) -> None:
    """As if TOKEN_ENCRYPTION_KEY had been replaced since sign-in."""
    other = Fernet(Fernet.generate_key()).encrypt(b"fake-refresh-token")
    await db_session.execute(update(GoogleCredential).values(encrypted_refresh_token=other))


async def test_a_fresh_access_token_is_obtained_with_the_stored_refresh_token(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    oauth: GoogleOAuth,
    cipher: TokenCipher,
    google: FakeGoogle,
    settings: Settings,
) -> None:
    token = await get_access_token(db_session, user_id, oauth, cipher)

    assert token == "fresh-access-token"
    assert google.refresh_requests == [
        {
            "grant_type": "refresh_token",
            "refresh_token": "fake-refresh-token",
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret.get_secret_value(),
        }
    ]


async def test_a_revoked_or_expired_refresh_token_requires_reconnecting(
    client: httpx2.AsyncClient,
    db_session: AsyncSession,
    user_id: uuid.UUID,
    oauth: GoogleOAuth,
    cipher: TokenCipher,
    google: FakeGoogle,
) -> None:
    google.refresh_token_is_valid = False

    with pytest.raises(ReconnectRequiredError):
        await get_access_token(db_session, user_id, oauth, cipher)

    assert await stored_credentials(db_session) == []
    # Still signed in to the app, but shown as disconnected.
    me = await client.get("/api/auth/me")
    assert me.json() == {"email": "tester@example.com", "google_connected": False}


async def test_signing_in_again_reconnects(
    client: httpx2.AsyncClient,
    db_session: AsyncSession,
    user_id: uuid.UUID,
    oauth: GoogleOAuth,
    cipher: TokenCipher,
    google: FakeGoogle,
) -> None:
    google.refresh_token_is_valid = False
    with pytest.raises(ReconnectRequiredError):
        await get_access_token(db_session, user_id, oauth, cipher)

    google.refresh_token_is_valid = True
    await sign_in(client, google)

    assert await get_access_token(db_session, user_id, oauth, cipher) == "fresh-access-token"


async def test_a_user_without_a_credential_must_reconnect(
    db_session: AsyncSession, oauth: GoogleOAuth, cipher: TokenCipher, google: FakeGoogle
) -> None:
    with pytest.raises(ReconnectRequiredError):
        await get_access_token(db_session, uuid.uuid4(), oauth, cipher)

    assert google.refresh_requests == []


async def test_an_unreadable_stored_token_requires_reconnecting(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    oauth: GoogleOAuth,
    cipher: TokenCipher,
    google: FakeGoogle,
) -> None:
    await corrupt_stored_token(db_session)

    with pytest.raises(ReconnectRequiredError):
        await get_access_token(db_session, user_id, oauth, cipher)

    assert await stored_credentials(db_session) == []
    assert google.refresh_requests == []


@pytest.mark.parametrize("outage", [*OUTAGES, (200, {"unexpected": "body"}), None])
async def test_a_google_outage_keeps_the_connection(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    oauth: GoogleOAuth,
    cipher: TokenCipher,
    google: FakeGoogle,
    outage: tuple[int, dict[str, str]] | None,
) -> None:
    google.outage = outage
    google.unreachable = outage is None

    with pytest.raises(GoogleUnavailableError):
        await get_access_token(db_session, user_id, oauth, cipher)

    assert await stored_credentials(db_session) == [user_id]


async def test_a_rejected_old_token_does_not_remove_a_newer_one(
    db_session: AsyncSession,
    user_id: uuid.UUID,
    settings: Settings,
    cipher: TokenCipher,
) -> None:
    class ReconnectsMeanwhile(GoogleOAuth):
        async def refresh_access_token(self, refresh_token: str) -> str:
            await db_session.execute(
                update(GoogleCredential).values(
                    encrypted_refresh_token=cipher.encrypt("newer-refresh-token")
                )
            )
            raise RefreshTokenRejectedError

    with pytest.raises(ReconnectRequiredError):
        await get_access_token(db_session, user_id, ReconnectsMeanwhile(settings), cipher)

    assert await stored_credentials(db_session) == [user_id]


async def test_disconnect_revokes_at_google_and_deletes_the_credential(
    client: httpx2.AsyncClient,
    db_session: AsyncSession,
    user_id: uuid.UUID,
    google: FakeGoogle,
) -> None:
    response = await client.post("/api/auth/disconnect", headers=SAME_ORIGIN)

    assert response.status_code == 204
    [revoke] = google.revoke_requests
    assert revoke.method == "POST"
    # In the body, never in the URL, where it would end up in logs.
    assert revoke.content == b"token=fake-refresh-token"
    assert not revoke.url.query
    assert await stored_credentials(db_session) == []
    me = await client.get("/api/auth/me")
    assert me.json()["google_connected"] is False


async def test_disconnect_succeeds_when_google_already_dropped_the_token(
    client: httpx2.AsyncClient,
    db_session: AsyncSession,
    user_id: uuid.UUID,
    google: FakeGoogle,
) -> None:
    google.refresh_token_is_valid = False

    response = await client.post("/api/auth/disconnect", headers=SAME_ORIGIN)

    assert response.status_code == 204
    assert await stored_credentials(db_session) == []


@pytest.mark.parametrize("outage", [*OUTAGES, (400, {"error": "invalid_request"}), None])
async def test_disconnect_keeps_the_credential_when_revoking_fails(
    client: httpx2.AsyncClient,
    db_session: AsyncSession,
    user_id: uuid.UUID,
    google: FakeGoogle,
    outage: tuple[int, dict[str, str]] | None,
) -> None:
    google.outage = outage
    google.unreachable = outage is None

    response = await client.post("/api/auth/disconnect", headers=SAME_ORIGIN)

    assert response.status_code == 502
    assert await stored_credentials(db_session) == [user_id]


async def test_disconnect_removes_an_unreadable_credential(
    client: httpx2.AsyncClient,
    db_session: AsyncSession,
    user_id: uuid.UUID,
    google: FakeGoogle,
) -> None:
    await corrupt_stored_token(db_session)

    response = await client.post("/api/auth/disconnect", headers=SAME_ORIGIN)

    assert response.status_code == 204
    assert google.revoke_requests == []
    assert await stored_credentials(db_session) == []


async def test_disconnecting_twice_succeeds(
    client: httpx2.AsyncClient, user_id: uuid.UUID, google: FakeGoogle
) -> None:
    await client.post("/api/auth/disconnect", headers=SAME_ORIGIN)

    response = await client.post("/api/auth/disconnect", headers=SAME_ORIGIN)

    assert response.status_code == 204
    assert len(google.revoke_requests) == 1


async def test_disconnect_leaves_other_users_connected(
    client: httpx2.AsyncClient,
    db_session: AsyncSession,
    user_id: uuid.UUID,
    google: FakeGoogle,
) -> None:
    client.cookies.clear()
    google.sub, google.email = "google-456", "second@example.com"
    await sign_in(client, google)

    await client.post("/api/auth/disconnect", headers=SAME_ORIGIN)

    assert await stored_credentials(db_session) == [user_id]


async def test_disconnect_requires_a_session(
    client: httpx2.AsyncClient, google: FakeGoogle
) -> None:
    response = await client.post("/api/auth/disconnect", headers=SAME_ORIGIN)

    assert response.status_code == 401
    assert google.revoke_requests == []
