import logging

from app.log_redaction import RedactOAuthCallback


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
