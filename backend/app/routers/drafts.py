"""Turning a message into a draft, and reading a draft back.

Nothing here writes to the calendar. Never log the message, the draft or the parser's errors.
"""

import uuid
from datetime import UTC, datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field, StringConstraints, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.drafts import TIME_ZONES, EventDraft
from app.models import SavedDraft
from app.parsing import EventParser, ParserResponseError, ParserUnavailableError
from app.ratelimit import RateLimiter
from app.security import CurrentUser
from app.services.drafts import find_draft, save_draft

MAX_TEXT_LENGTH = 2000

router = APIRouter(prefix="/api/drafts")


class CreateDraft(BaseModel):
    text: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_TEXT_LENGTH)
    ]
    # The browser's zone, so "3pm" means the user's 3pm.
    time_zone: str = Field(description="IANA name, e.g. Europe/Istanbul")

    @field_validator("time_zone")
    @classmethod
    def require_known_zone(cls, value: str) -> str:
        if value not in TIME_ZONES:
            raise ValueError("unknown time zone")
        return value


class DraftOut(BaseModel):
    id: uuid.UUID
    draft: EventDraft
    assumptions: list[str]
    warnings: list[str]

    @classmethod
    def of(cls, saved: SavedDraft) -> "DraftOut":
        return cls(
            id=saved.id,
            draft=EventDraft.model_validate(saved.draft),
            assumptions=saved.assumptions,
            warnings=saved.warnings,
        )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_draft(
    body: CreateDraft,
    request: Request,
    user: CurrentUser,
    db: Annotated[AsyncSession, Depends(get_session)],
) -> DraftOut:
    limiter: RateLimiter = request.app.state.parse_limiter
    wait = limiter.retry_after(user.id)
    if wait is not None:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests. Try again shortly.",
            headers={"Retry-After": str(wait)},
        )

    parser: EventParser = request.app.state.parser
    now = datetime.now(UTC).astimezone(ZoneInfo(body.time_zone))
    try:
        result = await parser.parse(body.text, now, body.time_zone)
    except ParserUnavailableError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "The assistant is unavailable. Try again."
        ) from None
    except ParserResponseError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "The assistant could not understand that. Try rephrasing it.",
        ) from None
    return DraftOut.of(await save_draft(db, user, result))


@router.get("/{draft_id}")
async def get_draft(
    draft_id: uuid.UUID, user: CurrentUser, db: Annotated[AsyncSession, Depends(get_session)]
) -> DraftOut:
    saved = await find_draft(db, user, draft_id)
    if saved is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Draft not found")
    return DraftOut.of(saved)
