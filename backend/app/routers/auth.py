"""Authentication endpoints. The browser reaches them through the frontend's /api proxy."""

import logging
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.crypto import TokenCipher
from app.db import get_session
from app.integrations.google_oauth import GoogleOAuth, GoogleUnavailableError, SignInError
from app.security import SESSION_COOKIE, CurrentUser
from app.services import google_connection
from app.services.auth import (
    SESSION_LIFETIME,
    end_all_sessions,
    end_session,
    is_google_connected,
    sign_in,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth")


class Me(BaseModel):
    email: str
    google_connected: bool


def _rejected(settings: Settings, error: SignInError) -> RedirectResponse:
    logger.warning("Sign-in did not complete: %s", error.reason)
    return RedirectResponse(f"{settings.app_origin}/?auth_error={error.reason}", status_code=303)


@router.get("/login")
async def login(request: Request) -> Response:
    google: GoogleOAuth = request.app.state.google_oauth
    try:
        return await google.redirect_to_google(request)
    except SignInError as error:
        return _rejected(request.app.state.settings, error)


@router.get("/callback")
async def callback(request: Request, db: Annotated[AsyncSession, Depends(get_session)]) -> Response:
    settings: Settings = request.app.state.settings
    google: GoogleOAuth = request.app.state.google_oauth
    cipher: TokenCipher = request.app.state.token_cipher
    try:
        grant = await google.complete_sign_in(request)
        token = await sign_in(db, grant, cipher, settings.allowed_email_set)
    except SignInError as error:
        return _rejected(settings, error)

    response = RedirectResponse(f"{settings.app_origin}/", status_code=303)
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.secure_cookies,
    )
    return response


@router.get("/me")
async def me(user: CurrentUser, db: Annotated[AsyncSession, Depends(get_session)]) -> Me:
    return Me(email=user.email, google_connected=await is_google_connected(db, user))


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    request: Request,
    db: Annotated[AsyncSession, Depends(get_session)],
    token: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
) -> Response:
    """End this browser's session. Succeeds even if it had already ended."""
    if token:
        await end_session(db, token)
    return _signed_out(request.app.state.settings)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(
    request: Request, user: CurrentUser, db: Annotated[AsyncSession, Depends(get_session)]
) -> Response:
    """End every session of this user, in every browser. The Google connection stays."""
    await end_all_sessions(db, user.id)
    return _signed_out(request.app.state.settings)


def _signed_out(settings: Settings) -> Response:
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    response.delete_cookie(
        SESSION_COOKIE, httponly=True, samesite="lax", secure=settings.secure_cookies
    )
    return response


@router.post("/disconnect", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect(
    request: Request, user: CurrentUser, db: Annotated[AsyncSession, Depends(get_session)]
) -> None:
    """Remove the app's access to the user's Google account. They stay signed in."""
    google: GoogleOAuth = request.app.state.google_oauth
    cipher: TokenCipher = request.app.state.token_cipher
    try:
        await google_connection.disconnect(db, user.id, google, cipher)
    except GoogleUnavailableError:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, "Could not reach Google. Try again."
        ) from None
