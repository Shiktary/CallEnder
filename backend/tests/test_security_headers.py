"""API responses carry the same security headers as the frontend's pages.

Next.js `headers()` does not reach responses that its /api rewrite fetches from FastAPI
(measured in T30), so the backend sets them itself; that also covers direct calls on :8000.
"""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.settings import make_settings

EXPECTED = {
    "content-security-policy": (
        "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'"
    ),
    "x-frame-options": "DENY",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
}


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(make_settings()))


@pytest.mark.parametrize(
    ("method", "path", "headers", "status"),
    [
        ("GET", "/api/health", {}, 200),
        ("GET", "/api/auth/me", {}, 401),
        ("POST", "/api/drafts", {"Origin": "https://evil.example"}, 403),
        ("GET", "/api/nothing-here", {}, 404),
        ("POST", "/api/auth/logout", {"Origin": "http://localhost:3000"}, 204),
    ],
)
def test_responses_carry_the_security_headers(
    client: TestClient, method: str, path: str, headers: dict[str, str], status: int
) -> None:
    response = client.request(method, path, headers=headers)

    assert response.status_code == status
    for name, value in EXPECTED.items():
        assert response.headers.get(name) == value, name
