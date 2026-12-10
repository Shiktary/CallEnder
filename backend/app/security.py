"""Checks applied to incoming requests."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import get_session
from app.models import User
from app.services.auth import end_all_sessions, find_session_user

SESSION_COOKIE = "ca_session"

# Methods that must not change anything, so they need no Origin check.
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


async def require_same_origin(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Middleware: refuse state-changing requests that did not come from the app.

    A middleware rather than a per-route dependency, so a new route cannot forget it.
    """
    app_origin: str = request.app.state.settings.app_origin
    if request.method not in SAFE_METHODS and request.headers.get("origin") != app_origin:
        return JSONResponse(
            {"detail": "Request origin is not allowed"}, status_code=status.HTTP_403_FORBIDDEN
        )
    return await call_next(request)


async def require_user(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_session)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> User:
    """Dependency for routes that need a signed-in user who is still on the allowlist."""
    user = await find_session_user(db, token) if token else None
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    settings: Settings = request.app.state.settings
    if user.email.lower() not in settings.allowed_email_set:
        # Removed from ALLOWED_EMAILS since signing in: end every one of their sessions.
        await end_all_sessions(db, user.id)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    return user


CurrentUser = Annotated[User, Depends(require_user)]
