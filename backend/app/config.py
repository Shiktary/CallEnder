"""Application settings, read from the environment and the repository's .env file.

A setting is declared here by the task that first needs it, so the backend never
demands credentials for features that do not exist yet.
"""

from pathlib import Path

from pydantic import SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class ConfigurationError(Exception):
    """Raised at startup when settings are missing or invalid."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_ignore_empty=True, extra="ignore")

    database_url: SecretStr
    app_origin: str

    @field_validator("database_url")
    @classmethod
    def require_psycopg_url(cls, value: SecretStr) -> SecretStr:
        # Checked here because SQLAlchemy's own error would print the password.
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("must start with postgresql+psycopg://")
        return value


def load_settings(env_file: Path | None = ENV_FILE) -> Settings:
    try:
        return Settings(_env_file=env_file)
    except ValidationError as error:
        problems = "\n".join(
            f"  {str(item['loc'][0]).upper()}: {item['msg']}" for item in error.errors()
        )
        # "from None" keeps the original error, which contains input values, out of logs.
        raise ConfigurationError(
            f"Invalid configuration. Set these in the environment or .env:\n{problems}"
        ) from None
