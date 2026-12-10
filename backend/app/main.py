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
from app.integrations.gemini import GeminiParser
from app.integrations.google_calendar import GoogleCalendar
from app.integrations.google_oauth import GoogleOAuth
from app.log_redaction import RedactOAuthCallback, quiet_leaky_libraries
from app.parsing import EventParser
from app.ratelimit import RateLimiter
from app.routers import auth, drafts, health
from app.security import add_security_headers, require_same_origin

_redact_oauth_callback = RedactOAuthCallback()
# Free-tier Gemini allows 15 requests a minute for the whole project, so each tester gets 5.
DEFAULT_PARSE_LIMIT = (5, 60)
# FastAPI reads a body before checking the session, so its size is capped first.
# The largest valid confirm body is about 119 KB (every text field at its maximum,
# JSON-escaped as surrogate pairs; see tests/test_body_limit.py); a bigger body gets 413.
MAX_BODY_BYTES = 256 * 1024


def create_app(
    settings: Settings | None = None,
    google_transport: httpx2.AsyncBaseTransport | None = None,
    parser: EventParser | None = None,
    parse_limit: tuple[int, int] | None = None,
    calendar_transport: httpx2.AsyncBaseTransport | None = None,
) -> FastAPI:
    """Application factory. Run with `uvicorn app.main:create_app --factory`."""
    settings = settings or load_settings()
    # Creating the engine does not connect; connections open on first use.
    engine = create_engine(settings.database_url.get_secret_value())
    logging.getLogger("uvicorn.access").addFilter(_redact_oauth_callback)
    quiet_leaky_libraries()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    app = FastAPI(
        title="Google Calendar Assistant",
        lifespan=lifespan,
        max_body_size=MAX_BODY_BYTES,
        # No /openapi.json, which also turns off /docs and /redoc (FastAPI serves them
        # only with a schema): nothing uses them, and they describe every endpoint.
        openapi_url=None,
    )
    app.state.settings = settings
    app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
    app.state.engine = engine
    app.state.calendar = GoogleCalendar(transport=calendar_transport)
    app.state.google_oauth = GoogleOAuth(settings, transport=google_transport)
    app.state.token_cipher = TokenCipher(settings.token_encryption_key)
    app.state.parser = parser or GeminiParser.from_api_key(
        settings.gemini_api_key.get_secret_value(), settings.gemini_model
    )
    # Per user: (requests, seconds). Each parse costs a model call.
    app.state.parse_limiter = RateLimiter(*(parse_limit or DEFAULT_PARSE_LIMIT))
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
    # Added last, so it runs outside the Origin check and also covers its 403.
    app.middleware("http")(add_security_headers)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(drafts.router)
    return app
