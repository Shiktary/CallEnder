"""Driving the app through a sign-in against the fake Google."""

from urllib.parse import parse_qs, urlsplit

import httpx2
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.db import get_session
from app.main import create_app
from tests.fake_google import FakeGoogle


def client_for(
    settings: Settings, google: FakeGoogle, db_session: AsyncSession
) -> httpx2.AsyncClient:
    app = create_app(settings, google_transport=google.transport)
    app.dependency_overrides[get_session] = lambda: db_session
    return httpx2.AsyncClient(transport=httpx2.ASGITransport(app=app), base_url=settings.app_origin)


async def start_sign_in(client: httpx2.AsyncClient, google: FakeGoogle) -> dict[str, str]:
    response = await client.get("/api/auth/login")
    assert response.status_code == 302
    query = parse_qs(urlsplit(response.headers["location"]).query)
    params = {name: values[0] for name, values in query.items()}
    google.nonce = params["nonce"]
    google.code_challenge = params["code_challenge"]
    return params


async def sign_in(client: httpx2.AsyncClient, google: FakeGoogle) -> httpx2.Response:
    params = await start_sign_in(client, google)
    return await client.get(
        "/api/auth/callback", params={"code": "fake-code", "state": params["state"]}
    )
