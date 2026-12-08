"""Using and ending a user's stored Google connection.

A credential that can no longer work is deleted, so `google_connected` turns false
and signing in again is how the user reconnects.
"""

import logging
import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import TokenCipher, TokenDecryptionError
from app.integrations.google_oauth import GoogleOAuth, RefreshTokenRejectedError
from app.models import GoogleCredential

logger = logging.getLogger(__name__)


class ReconnectRequiredError(Exception):
    """The user has to sign in with Google again before the calendar can be used."""


async def get_access_token(
    db: AsyncSession, user_id: uuid.UUID, google: GoogleOAuth, cipher: TokenCipher
) -> str:
    """A fresh access token for one use. Access tokens are never stored.

    Raises ReconnectRequiredError, or GoogleUnavailableError if trying later may work.
    Commits when it has to delete a dead credential.
    """
    credential = await db.get(GoogleCredential, user_id, populate_existing=True)
    if credential is None:
        raise ReconnectRequiredError
    encrypted = credential.encrypted_refresh_token
    try:
        return await google.refresh_access_token(cipher.decrypt(encrypted))
    except (TokenDecryptionError, RefreshTokenRejectedError) as error:
        logger.warning("Google connection is no longer usable: %s", type(error).__name__)
        await _delete_credential(db, user_id, encrypted)
        raise ReconnectRequiredError from None


async def disconnect(
    db: AsyncSession, user_id: uuid.UUID, google: GoogleOAuth, cipher: TokenCipher
) -> None:
    """Revoke the app's access at Google, then forget the credential.

    Raises GoogleUnavailableError and keeps the credential if revoking fails, so the
    user is never told access was removed when it was not.
    """
    credential = await db.get(GoogleCredential, user_id, populate_existing=True)
    if credential is None:
        return
    encrypted = credential.encrypted_refresh_token
    try:
        refresh_token = cipher.decrypt(encrypted)
    except TokenDecryptionError:
        # Nothing to send to Google; the user can still remove access in their account.
        logger.warning("Deleting an unreadable Google credential without revoking it")
    else:
        await google.revoke(refresh_token)
    await _delete_credential(db, user_id, encrypted)


async def _delete_credential(db: AsyncSession, user_id: uuid.UUID, encrypted: bytes) -> None:
    # Matching the ciphertext spares a newer credential stored by a concurrent sign-in.
    await db.execute(
        delete(GoogleCredential).where(
            GoogleCredential.user_id == user_id,
            GoogleCredential.encrypted_refresh_token == encrypted,
        )
    )
    await db.commit()
