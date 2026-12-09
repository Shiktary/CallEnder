import traceback
from pathlib import Path

import pytest

from app.config import ConfigurationError, load_database_settings, load_settings
from tests.settings import SETTINGS_VALUES, make_settings


def set_all(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in SETTINGS_VALUES.items():
        monkeypatch.setenv(name.upper(), value)


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in SETTINGS_VALUES:
        monkeypatch.delenv(name.upper(), raising=False)


def test_settings_are_read_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    set_all(monkeypatch)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db/app")

    settings = load_settings(env_file=None)

    assert settings.database_url.get_secret_value() == "postgresql+psycopg://db/app"
    assert settings.app_origin == "http://localhost:3000"


def test_settings_are_read_from_an_env_file_with_unrelated_keys(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    lines = [f"{name.upper()}={value}" for name, value in SETTINGS_VALUES.items()]
    env_file.write_text("\n".join([*lines, "POSTGRES_USER=someone", ""]))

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


def test_allowed_emails_are_split_and_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    set_all(monkeypatch)
    monkeypatch.setenv("ALLOWED_EMAILS", " A@Example.com, b@example.com ,")

    settings = load_settings(env_file=None)

    assert settings.allowed_email_set == {"a@example.com", "b@example.com"}


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("ALLOWED_EMAILS", " , "),
        ("TOKEN_ENCRYPTION_KEY", "hunter2-not-a-key"),
        ("SESSION_SECRET", "hunter2"),
    ],
)
def test_unusable_values_are_rejected_without_printing_them(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    set_all(monkeypatch)
    monkeypatch.setenv(name, value)

    with pytest.raises(ConfigurationError, match=name) as error:
        load_settings(env_file=None)

    assert "hunter2" not in "".join(traceback.format_exception(error.value))


def test_migrations_need_only_the_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://db/app")

    settings = load_database_settings(env_file=None)

    assert settings.database_url.get_secret_value() == "postgresql+psycopg://db/app"


def test_app_origin_ignores_a_trailing_slash() -> None:
    # Browsers send Origin without one, and the request check compares exactly.
    settings = make_settings(
        database_url="postgresql+psycopg://unused", app_origin="http://localhost:3000/"
    )

    assert settings.app_origin == "http://localhost:3000"


def test_the_gemini_key_is_required_and_the_model_has_a_default(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    set_all(monkeypatch)
    monkeypatch.delenv("GEMINI_API_KEY")
    with pytest.raises(ConfigurationError, match="GEMINI_API_KEY"):
        load_settings(env_file=None)

    monkeypatch.setenv("GEMINI_API_KEY", "hunter2")
    settings = load_settings(env_file=None)

    assert settings.gemini_model == "gemini-3.8-flash"
    assert "hunter2" not in repr(settings)
