"""Application settings, read from the environment and the repository's .env file.

A setting is declared here by the task that first needs it, so the backend never
demands credentials for features that do not exist yet.
"""

from pathlib import Path

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class ConfigurationError(Exception):
    """Raised at startup when settings are missing or invalid."""


class DatabaseSettings(BaseSettings):
    """All that database migrations need."""

    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    database_url: SecretStr

    @field_validator("database_url")
    @classmethod
    def require_psycopg_url(cls, value: SecretStr) -> SecretStr:
        # Checked here because SQLAlchemy's own error would print the password.
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("must start with postgresql+psycopg://")
        return value


class Settings(DatabaseSettings):
    app_origin: str
    google_client_id: str
    google_client_secret: SecretStr
    google_redirect_uri: str
    # Signs the short-lived cookie that carries OAuth state during sign-in.
    session_secret: SecretStr = Field(min_length=32)
    token_encryption_key: SecretStr
    allowed_emails: str
    gemini_api_key: SecretStr
    gemini_model: str = "gemini-3.8-flash"

    @field_validator("app_origin")
    @classmethod
    def strip_trailing_slash(cls, value: str) -> str:
        return value.rstrip("/")

    @field_validator("token_encryption_key")
    @classmethod
    def require_fernet_key(cls, value: SecretStr) -> SecretStr:
        try:
            Fernet(value.get_secret_value())
        except ValueError:
            raise ValueError("must be 32 URL-safe base64-encoded bytes") from None
        return value

    @field_validator("allowed_emails")
    @classmethod
    def require_an_email(cls, value: str) -> str:
        if not any(part.strip() for part in value.split(",")):
            raise ValueError("must list at least one email address")
        return value

    @property
    def allowed_email_set(self) -> frozenset[str]:
        parts = (part.strip().lower() for part in self.allowed_emails.split(","))
        return frozenset(part for part in parts if part)

    @property
    def secure_cookies(self) -> bool:
        return self.app_origin.startswith("https://")


def load_database_settings(env_file: Path | None = ENV_FILE) -> DatabaseSettings:
    return _load(DatabaseSettings, env_file)


def load_settings(env_file: Path | None = ENV_FILE) -> Settings:
    return _load(Settings, env_file)


def _load[T: DatabaseSettings](settings_class: type[T], env_file: Path | None) -> T:
    try:
        return settings_class(_env_file=env_file)
    except ValidationError as error:
        problems = "\n".join(
            f"  {str(item['loc'][0]).upper()}: {item['msg']}" for item in error.errors()
        )
        # "from None" keeps the original error, which contains input values, out of logs.
        raise ConfigurationError(
            f"Invalid configuration. Set these in the environment or .env:\n{problems}"
        ) from None
