"""Keeps secrets and event text out of the logs.

The one-time authorization code is removed from uvicorn's access log. Libraries that write
secrets or event text at DEBUG level are held at INFO, so turning on DEBUG logging for the
app cannot leak them: Authlib logs the PKCE code verifier and request tokens, and the Gemini
SDK logs the model's answer when streaming.
"""

import logging

CALLBACK_PATH = "/api/auth/callback"
LEAKY_AT_DEBUG = ("authlib", "google_genai")


def quiet_leaky_libraries() -> None:
    for name in LEAKY_AT_DEBUG:
        logging.getLogger(name).setLevel(logging.INFO)


class RedactOAuthCallback(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Access log arguments: client address, method, path with query, version, status.
        args = record.args
        if isinstance(args, tuple) and len(args) == 5 and str(args[2]).startswith(CALLBACK_PATH):
            record.args = (args[0], args[1], f"{CALLBACK_PATH}?[redacted]", args[3], args[4])
        return True
