"""Complete, fake application settings for tests."""

from typing import Any

from cryptography.fernet import Fernet

from app.config import Settings

SETTINGS_VALUES: dict[str, str] = {
    "database_url": "postgresql+psycopg://unused",
    "app_origin": "http://localhost:3000",
    "google_client_id": "test-client.apps.googleusercontent.com",
    "google_client_secret": "test-client-secret",
    "google_redirect_uri": "http://localhost:3000/api/auth/callback",
    "session_secret": "test-session-secret-that-is-long-enough",
    "token_encryption_key": Fernet.generate_key().decode(),
    "allowed_emails": "tester@example.com, Second@Example.com",
    "gemini_api_key": "test-gemini-key",
}


def make_settings(**overrides: Any) -> Settings:
    return Settings(**{**SETTINGS_VALUES, **overrides})
