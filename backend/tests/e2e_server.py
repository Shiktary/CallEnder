"""The backend for the browser test: the real app, with Google and Gemini faked.

Playwright starts it (`frontend/playwright.config.ts`): `uv run python -m tests.e2e_server`.
Everything Google and Gemini would answer comes from the fakes the other tests use, so
Authlib's state, PKCE and ID token checks, the Gemini parser's guest filter and the
calendar payload all run for real. Only for tests: it signs anyone in as the test user.
"""

import json
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlencode

import httpx2
import uvicorn
from alembic import command
from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse

from app.integrations.gemini import GeminiParser
from app.main import create_app
from tests.conftest import alembic_config
from tests.database import create_test_database
from tests.fake_calendar import FakeCalendar
from tests.fake_genai import FakeGenAI
from tests.fake_google import FakeGoogle
from tests.settings import make_settings

APP_ORIGIN = "http://localhost:3100"
HOST = "localhost"
PORT = 8100
CONSENT_URL = f"http://{HOST}:{PORT}/fake-google/authorize"

# The model's answer to any message. One suggested guest is not in the browser test's
# text, so the real guest filter must drop it.
MODEL_REPLY = {
    "title": "Lunch with Sam",
    "start_date": "2026-12-18",
    "start_time": "13:00",
    "end_date": "2026-12-18",
    "end_time": "14:00",
    "location": "Cafe Nero",
    "guests": ["sam@example.com", "boss@example.org"],
    "assumptions": ["Lasts 60 minutes"],
}


class BrowserGoogle(FakeGoogle):
    """FakeGoogle, with the sign-in page moved to this server so a browser can visit it."""

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        response = super().handle(request)
        if request.url.path == "/.well-known/openid-configuration":
            metadata = response.json()
            metadata["authorization_endpoint"] = CONSENT_URL
            return httpx2.Response(200, json=metadata)
        return response


def fake_google_routes(
    google: FakeGoogle, calendar: FakeCalendar, registered_uri: str
) -> APIRouter:
    router = APIRouter(prefix="/fake-google")

    @router.get("/authorize")
    def authorize(
        redirect_uri: str, state: str, nonce: str, code_challenge: str
    ) -> RedirectResponse:
        """Google's consent screen, where the test user always agrees at once."""
        if redirect_uri != registered_uri:
            raise HTTPException(400, "redirect_uri_mismatch")
        google.nonce = nonce
        google.code_challenge = code_challenge
        query = urlencode({"code": "fake-code", "state": state})
        return RedirectResponse(f"{redirect_uri}?{query}", status_code=303)

    @router.get("/calendar-events")
    def calendar_events() -> list[dict[str, Any]]:
        """What the fake Google Calendar has stored, for the test to check."""
        return list(calendar.events.values())

    return router


def main() -> None:
    database_url = create_test_database(suffix="_e2e", fresh=True)
    command.upgrade(alembic_config(database_url), "head")
    settings = make_settings(
        database_url=database_url,
        app_origin=APP_ORIGIN,
        google_redirect_uri=f"{APP_ORIGIN}/api/auth/callback",
    )
    google = BrowserGoogle(settings.google_client_id)
    calendar = FakeCalendar()
    model = FakeGenAI(SimpleNamespace(text=json.dumps(MODEL_REPLY)))
    app = create_app(
        settings,
        google_transport=google.transport,
        parser=GeminiParser(model, "fake-model"),  # type: ignore[arg-type]
        calendar_transport=calendar.transport,
    )
    app.include_router(fake_google_routes(google, calendar, settings.google_redirect_uri))
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    main()
