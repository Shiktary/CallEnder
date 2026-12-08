"""Sign-in endpoints. The browser reaches them through the frontend's /api proxy."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.crypto import TokenCipher
from app.db import get_session
from app.integrations.google_oauth import GoogleOAuth, SignInError
from app.services.auth import SESSION_LIFETIME, sign_in

SESSION_COOKIE = "ca_session"

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth")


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
