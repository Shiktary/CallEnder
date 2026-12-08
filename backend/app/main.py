import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import async_sessionmaker
from starlette.middleware.sessions import SessionMiddleware

from app.config import Settings, load_settings
from app.crypto import TokenCipher
from app.db import create_engine
from app.integrations.google_oauth import GoogleOAuth
from app.log_redaction import RedactOAuthCallback
from app.routers import auth, health
from app.security import require_same_origin

_redact_oauth_callback = RedactOAuthCallback()


def create_app(
    settings: Settings | None = None,
    google_transport: httpx2.AsyncBaseTransport | None = None,
) -> FastAPI:
    """Application factory. Run with `uvicorn app.main:create_app --factory`."""
    settings = settings or load_settings()
    # Creating the engine does not connect; connections open on first use.
    engine = create_engine(settings.database_url.get_secret_value())
    logging.getLogger("uvicorn.access").addFilter(_redact_oauth_callback)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(title="Google Calendar Assistant", lifespan=lifespan)
    app.state.settings = settings
    app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app.state.google_oauth = GoogleOAuth(settings, transport=google_transport)
    app.state.token_cipher = TokenCipher(settings.token_encryption_key)
    # Holds only the OAuth state while the user is at Google. Not the login session.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret.get_secret_value(),
        session_cookie="ca_oauth_state",
        max_age=600,
        same_site="lax",
        https_only=settings.secure_cookies,
    )
    app.middleware("http")(require_same_origin)
    app.include_router(health.router)
    app.include_router(auth.router)
    return app
