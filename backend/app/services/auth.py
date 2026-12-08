"""Deciding who may sign in, and recording the result."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import TokenCipher
from app.integrations.google_oauth import CALENDAR_SCOPE, GoogleGrant, SignInError
from app.models import GoogleCredential, User, UserSession

# Matches how long Google's authorization lasts while the OAuth app is in Testing.
SESSION_LIFETIME = timedelta(days=7)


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
