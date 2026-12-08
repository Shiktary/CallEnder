from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import TokenCipher
from app.models import GoogleCredential, User, UserSession

pytestmark = pytest.mark.anyio


def new_user(google_sub: str = "google-123") -> User:
    return User(google_sub=google_sub, email="tester@example.com")


def new_session(user: User, token_hash: str = "a" * 64) -> UserSession:
    return UserSession(
        user_id=user.id,
        token_hash=token_hash,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )


async def test_refresh_token_is_not_stored_in_plaintext(db_session: AsyncSession) -> None:
    cipher = TokenCipher(SecretStr(Fernet.generate_key().decode()))
    user = new_user()
    db_session.add(user)
    await db_session.flush()
    db_session.add(
        GoogleCredential(
            user_id=user.id,
            encrypted_refresh_token=cipher.encrypt("refresh-token-value"),
            scopes="openid email",
        )
    )
    await db_session.commit()

    stored = await db_session.scalar(
        text("SELECT encrypted_refresh_token FROM google_credentials WHERE user_id = :id"),
        {"id": user.id},
    )

    assert b"refresh-token-value" not in bytes(stored)
    assert cipher.decrypt(bytes(stored)) == "refresh-token-value"


async def test_a_google_account_maps_to_one_user(db_session: AsyncSession) -> None:
    db_session.add(new_user())
    await db_session.flush()
    db_session.add(new_user())

    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_session_token_hashes_are_unique(db_session: AsyncSession) -> None:
    user = new_user()
    db_session.add(user)
    await db_session.flush()
    db_session.add(new_session(user))
    await db_session.flush()
    db_session.add(new_session(user))

    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_deleting_a_user_removes_sessions_and_credentials(
    db_session: AsyncSession,
) -> None:
    user = new_user()
    db_session.add(user)
    await db_session.flush()
    db_session.add(new_session(user))
    db_session.add(GoogleCredential(user_id=user.id, encrypted_refresh_token=b"x", scopes="openid"))
    await db_session.commit()

    await db_session.execute(delete(User).where(User.id == user.id))

    for model in (UserSession, GoogleCredential):
        assert await db_session.scalar(select(func.count()).select_from(model)) == 0
