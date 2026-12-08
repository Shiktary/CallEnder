from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.config import Settings
from app.main import create_app


def test_health_reports_ok() -> None:
    settings = Settings(
        database_url=SecretStr("postgresql+psycopg://unused"),
        app_origin="http://localhost:3000",
    )
    client = TestClient(create_app(settings))

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
