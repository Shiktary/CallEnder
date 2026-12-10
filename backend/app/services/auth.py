"""Deciding who may sign in, and recording the result."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import TokenCipher
from app.integrations.google_oauth import CALENDAR_SCOPE, GoogleGrant, SignInError
from app.models import GoogleCredential, SavedDraft, User, UserSession

# Matches how long Google's authorization lasts while the OAuth app is in Testing.
SESSION_LIFETIME = timedelta(days=7)
# Drafts hold event text. The frontend never reads one back by ID and signing in reloads
# the page, so no session can still use a draft older than a session lasts.
DRAFT_RETENTION = SESSION_LIFETIME


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def sign_in(
    db: AsyncSession,
    grant: GoogleGrant,
    cipher: TokenCipher,
    allowed_emails: frozenset[str],
) -> str:
    """Store the user and their Google credential, and return a new session token."""
    if not grant.email_verified or grant.email.lower() not in allowed_emails:
        raise SignInError("not_allowed")
    # Google lets people untick individual permissions on the consent screen.
    if CALENDAR_SCOPE not in grant.scopes:
        raise SignInError("calendar_permission")
    if not grant.refresh_token:
        raise SignInError("sign_in_failed")

    user_id = (
        await db.execute(
            insert(User)
            .values(google_sub=grant.sub, email=grant.email)
            .on_conflict_do_update(index_elements=[User.google_sub], set_={"email": grant.email})
            .returning(User.id)
        )
    ).scalar_one()

    credential = {
        "encrypted_refresh_token": cipher.encrypt(grant.refresh_token),
        "scopes": " ".join(sorted(grant.scopes)),
    }
    await db.execute(
        insert(GoogleCredential)
        .values(user_id=user_id, **credential)
        .on_conflict_do_update(
            index_elements=[GoogleCredential.user_id],
            set_={**credential, "updated_at": func.now()},
        )
    )

    await _delete_old_data(db)

    token = secrets.token_urlsafe(32)
    db.add(
        UserSession(
            user_id=user_id,
            token_hash=hash_session_token(token),
            expires_at=datetime.now(UTC) + SESSION_LIFETIME,
        )
    )
    await db.commit()
    return token


async def _delete_old_data(db: AsyncSession) -> None:
    """Delete every user's expired sessions and drafts past DRAFT_RETENTION.

    Run on each sign-in, which anyone using the app does at least weekly (sessions and
    Google's Testing-status consent last 7 days), so no scheduler is needed. If nobody
    signs in, nothing is deleted.
    """
    await db.execute(delete(UserSession).where(UserSession.expires_at <= func.now()))
    await db.execute(delete(SavedDraft).where(SavedDraft.created_at < func.now() - DRAFT_RETENTION))


async def find_session_user(db: AsyncSession, token: str) -> User | None:
    """The user a session token belongs to, unless the session expired or ended."""
    return await db.scalar(
        select(User)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            UserSession.token_hash == hash_session_token(token),
            UserSession.expires_at > func.now(),
        )
    )


async def end_session(db: AsyncSession, token: str) -> None:
    await db.execute(delete(UserSession).where(UserSession.token_hash == hash_session_token(token)))
    await db.commit()


async def end_all_sessions(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(delete(UserSession).where(UserSession.user_id == user_id))
    await db.commit()


async def is_google_connected(db: AsyncSession, user: User) -> bool:
    return await db.get(GoogleCredential, user.id) is not None
