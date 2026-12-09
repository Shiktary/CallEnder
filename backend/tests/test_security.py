"""Security requirements from the brief that no single feature's tests cover on their own.

Each test walks the whole signed-in flow, so a leak added anywhere along it is caught.
"""

import logging
from datetime import date, time

import httpx2
import pytest

from app.config import Settings
from app.drafts import ValidEvent
from app.parsing import ParserUnavailableError
from tests.fake_google import FakeGoogle
from tests.fake_parser import FakeParser
from tests.signin import sign_in

pytestmark = pytest.mark.anyio

ORIGIN = {"Origin": "http://localhost:3000"}
ZONE = "Europe/Istanbul"
TEXT = "lunch with secret-guest@example.com about the secret merger"
GOOGLE_TOKENS = ["fake-access-token", "fake-refresh-token", "fresh-access-token"]
APP_URL = "http://localhost:3000/"


def reviewed() -> dict[str, object]:
    return ValidEvent(
        title="secret merger lunch",
        start_date=date(2026, 12, 11),
        start_time=time(13, 0),
        end_date=date(2026, 12, 11),
        end_time=time(14, 0),
        time_zone=ZONE,
        guests=["secret-guest@example.com"],
    ).model_dump(mode="json")


def visible_to_browser(response: httpx2.Response) -> str:
    """Everything the browser receives: status, every header (cookies, redirects) and body."""
    headers = "\n".join(f"{name}: {value}" for name, value in response.headers.multi_items())
    return f"{response.status_code}\n{headers}\n{response.text}"


def record_id_tokens(google: FakeGoogle) -> list[str]:
    """Collects every ID token the fake Google issues, to look for it later."""
    issued: list[str] = []
    issue = google.token

    def recording(request: httpx2.Request) -> httpx2.Response:
        response = issue(request)
        if response.status_code == 200:
            issued.append(response.json()["id_token"])
        return response

    google.token = recording  # type: ignore[method-assign]
    return issued


async def full_flow(client: httpx2.AsyncClient, google: FakeGoogle) -> list[httpx2.Response]:
    """Sign in, read the session, parse, read the draft, confirm, disconnect."""
    responses = [await client.get("/api/auth/login")]
    responses.append(await sign_in(client, google))
    responses.append(await client.get("/api/auth/me"))
    created = await client.post(
        "/api/drafts", json={"text": TEXT, "time_zone": ZONE}, headers=ORIGIN
    )
    assert created.status_code == 201
    draft_id = created.json()["id"]
    responses.append(created)
    responses.append(await client.get(f"/api/drafts/{draft_id}"))
    confirmed = await client.post(
        f"/api/drafts/{draft_id}/confirm", json=reviewed(), headers=ORIGIN
    )
    assert confirmed.status_code == 200
    responses.append(confirmed)
    responses.append(await client.post("/api/auth/disconnect", headers=ORIGIN))
    return responses


async def test_no_google_token_reaches_the_browser(
    client: httpx2.AsyncClient, google: FakeGoogle
) -> None:
    id_tokens = record_id_tokens(google)

    responses = await full_flow(client, google)

    assert id_tokens
    for response in responses:
        seen = visible_to_browser(response)
        for token in [*GOOGLE_TOKENS, *id_tokens]:
            assert token not in seen, response.request.url


async def test_the_whole_flow_logs_no_secret_token_or_event_text(
    client: httpx2.AsyncClient,
    google: FakeGoogle,
    fake_parser: FakeParser,
    settings: Settings,
    caplog: pytest.LogCaptureFixture,
) -> None:
    id_tokens = record_id_tokens(google)
    with caplog.at_level(logging.DEBUG):
        await full_flow(client, google)
        # A failing parse is where an error message is most likely to echo the text.
        await sign_in(client, google)
        fake_parser.error = ParserUnavailableError()
        failed = await client.post(
            "/api/drafts", json={"text": TEXT, "time_zone": ZONE}, headers=ORIGIN
        )
        assert failed.status_code == 503

    # The test's own client logs the URLs it calls, such as the callback's code: that is
    # not the app's log. The app's calls to Google are kept.
    logged = "\n".join(
        record.getMessage()
        for record in caplog.records
        if not (record.name == "httpx2" and APP_URL in record.getMessage())
    )
    session_cookie = client.cookies["ca_session"]
    secrets = [
        *GOOGLE_TOKENS,
        session_cookie,
        "fake-code",
        *(
            value if isinstance(value, str) else value.get_secret_value()
            for value in (
                settings.google_client_secret,
                settings.session_secret,
                settings.token_encryption_key,
                settings.gemini_api_key,
            )
        ),
        *id_tokens,
    ]
    for secret in secrets:
        assert secret not in logged
    assert "secret" not in logged.replace("client_secret", "")
    assert "secret-guest@example.com" not in logged
    # PKCE's verifier proves this server started the sign-in; it must stay secret too.
    assert "code_verifier" not in logged
