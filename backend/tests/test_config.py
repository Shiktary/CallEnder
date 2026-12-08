import traceback
from pathlib import Path

import pytest

from app.config import ConfigurationError, load_settings


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("APP_ORIGIN", raising=False)


def test_settings_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db/app")
    monkeypatch.setenv("APP_ORIGIN", "http://localhost:3000")

    settings = load_settings(env_file=None)

    assert settings.database_url.get_secret_value() == "postgresql+psycopg://db/app"
    assert settings.app_origin == "http://localhost:3000"


def test_settings_are_read_from_an_env_file_with_unrelated_keys(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=postgresql+psycopg://db/app\n"
        "APP_ORIGIN=http://localhost:3000\n"
        "GEMINI_API_KEY=\n"
        "POSTGRES_USER=someone\n"
    )

    settings = load_settings(env_file=env_file)

    assert settings.app_origin == "http://localhost:3000"


def test_every_missing_setting_is_named() -> None:
    with pytest.raises(ConfigurationError) as error:
        load_settings(env_file=None)

    assert "DATABASE_URL" in str(error.value)
    assert "APP_ORIGIN" in str(error.value)


def test_empty_value_counts_as_missing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "")
    monkeypatch.setenv("APP_ORIGIN", "http://localhost:3000")

    with pytest.raises(ConfigurationError, match="DATABASE_URL"):
        load_settings(env_file=None)


def test_configuration_error_does_not_leak_other_values(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://user:hunter2@db/app")

    with pytest.raises(ConfigurationError) as error:
        load_settings(env_file=None)

    assert "hunter2" not in "".join(traceback.format_exception(error.value))


def test_unsupported_database_url_is_rejected_without_printing_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "user:hunter2@db/app")
    monkeypatch.setenv("APP_ORIGIN", "http://localhost:3000")

    with pytest.raises(ConfigurationError, match="DATABASE_URL") as error:
        load_settings(env_file=None)

    assert "hunter2" not in "".join(traceback.format_exception(error.value))
