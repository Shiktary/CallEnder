"""Keeps the one-time authorization code out of uvicorn's access log."""

import logging

CALLBACK_PATH = "/api/auth/callback"


class RedactOAuthCallback(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Access log arguments: client address, method, path with query, version, status.
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and str(args[2]).startswith(CALLBACK_PATH):
            record.args = (args[0], args[1], f"{CALLBACK_PATH}?[redacted]", args[3], args[4])
        return True
