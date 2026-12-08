from fastapi.testclient import TestClient

from app.main import create_app
from tests.settings import make_settings


def test_health_reports_ok() -> None:
    client = TestClient(create_app(make_settings()))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
