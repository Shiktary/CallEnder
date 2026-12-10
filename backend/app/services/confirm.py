"""Confirming a draft: the only place a calendar event is created.

The draft row stays locked from the first check to the commit. A confirm that arrives
while another holds the lock gets DraftBusyError at once (not a wait); a later one finds
the stored result. The event ID comes from the draft, so even a lost response is safe to
retry: Google answers "already exists" and we read back the event the first attempt created.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from app.crypto import TokenCipher
from app.drafts import ValidEvent
from app.integrations.google_calendar import (
    EventAlreadyExistsError,
    GoogleCalendar,
    event_id_for,
)
from app.integrations.google_oauth import GoogleOAuth
from app.models import SavedDraft, User
from app.services.drafts import find_draft
from app.services.google_connection import get_access_token


async def confirm_draft(
    db: AsyncSession,
    user: User,
    draft_id: uuid.UUID,
    event: ValidEvent,
    google: GoogleOAuth,
    cipher: TokenCipher,
    calendar: GoogleCalendar,
) -> SavedDraft | None:
    """The confirmed draft, or None if it is not this user's.

    Raises DraftBusyError while another request is confirming the same draft, and
    ReconnectRequiredError, GoogleUnavailableError or a CalendarError; the draft is then
    unchanged and can be confirmed again. A repeat confirm of a confirmed draft returns
    it as it is, whatever `event` says: the calendar already has the first version.
    """
    saved = await find_draft(db, user, draft_id, lock=True)
    if saved is None or saved.html_link is not None:
        return saved

    # May commit (and so release the lock) when it deletes a dead credential; it then raises.
    token = await get_access_token(db, user.id, google, cipher)
    event_id = event_id_for(saved.id)
    try:
        created = await calendar.insert_event(token, event, event_id)
    except EventAlreadyExistsError:
        created = await calendar.get_event(token, event_id)

    saved.draft = event.model_dump(mode="json")
    saved.html_link = created.html_link
    saved.confirmed_at = datetime.now(UTC)
    await db.commit()
    return saved
