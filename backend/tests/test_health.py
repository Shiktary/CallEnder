import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.settings import make_settings


def test_health_reports_ok() -> None:
    client = TestClient(create_app(make_settings()))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect"])
def test_the_api_is_not_described_to_anyone(path: str) -> None:
    # Nothing uses these pages, and they list every endpoint without a session.
    client = TestClient(create_app(make_settings()))

    response = client.get(path)

    assert response.status_code == 404
