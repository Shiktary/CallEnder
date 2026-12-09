"""Saving and finding drafts. A draft belongs to one user and is invisible to others."""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SavedDraft, User
from app.parsing import ParseResult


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

    With `lock`, other requests for the same draft wait until this transaction ends.
    """
    query = select(SavedDraft).where(SavedDraft.id == draft_id, SavedDraft.user_id == user.id)
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    return await db.scalar(query)
