"""Saving and finding drafts. A draft belongs to one user and is invisible to others."""

import uuid

from psycopg.errors import LockNotAvailable
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SavedDraft, User
from app.parsing import ParseResult


class DraftBusyError(Exception):
    """Another request holds the draft's lock: it is being confirmed right now."""


async def save_draft(db: AsyncSession, user: User, result: ParseResult) -> SavedDraft:
    saved = SavedDraft(
        user_id=user.id,
        draft=result.draft.model_dump(mode="json"),
        assumptions=result.assumptions,
        warnings=result.warnings,
    )
    db.add(saved)
    await db.commit()
    return saved


async def find_draft(
    db: AsyncSession, user: User, draft_id: uuid.UUID, *, lock: bool = False
) -> SavedDraft | None:
    """The user's own draft, or None, whether it is missing or someone else's.

    With `lock`, the draft is locked until this transaction ends. If another request
    holds that lock, DraftBusyError is raised at once instead of waiting, so waiting
    requests do not each hold a database connection. Only the user's own rows are
    locked, so another user's draft is None whether it is locked or not.
    """
    query = select(SavedDraft).where(SavedDraft.id == draft_id, SavedDraft.user_id == user.id)
    if not lock:
        return await db.scalar(query)
    query = query.with_for_update(nowait=True).execution_options(populate_existing=True)
    try:
        return await db.scalar(query)
    except OperationalError as error:
        if not isinstance(error.orig, LockNotAvailable):
            raise
        await db.rollback()  # the failed statement left the transaction aborted
        raise DraftBusyError from None
