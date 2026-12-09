import logging

from app.log_redaction import RedactOAuthCallback
from app.main import create_app
from tests.settings import make_settings


def access_record(path: str) -> logging.LogRecord:
    # The argument layout of uvicorn's access log.
    return logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        0,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", path, "1.1", 303),
        None,
    )


def test_authorization_code_is_removed_from_the_access_log() -> None:
    record = access_record("/api/auth/callback?state=abc&code=secret-code")

    assert RedactOAuthCallback().filter(record)
    assert "secret-code" not in record.getMessage()
    assert "/api/auth/callback" in record.getMessage()


def test_other_requests_are_logged_unchanged() -> None:
    record = access_record("/api/health?verbose=1")

    RedactOAuthCallback().filter(record)

    assert "/api/health?verbose=1" in record.getMessage()


def test_libraries_that_log_secrets_at_debug_stay_quiet_when_the_app_debugs() -> None:
    root = logging.getLogger()
    previous = root.level
    root.setLevel(logging.DEBUG)
    try:
        create_app(make_settings())
        for name in ("authlib.integrations.base_client.sync_app", "google_genai.models"):
            assert not logging.getLogger(name).isEnabledFor(logging.DEBUG), name
    finally:
        root.setLevel(previous)
