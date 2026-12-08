"""Google sign-in (OAuth 2.0 authorization code flow with PKCE and OpenID Connect).

Authlib checks the state, the PKCE verifier, and the ID token's signature and nonce.
"""

from dataclasses import dataclass, field

import httpx2
from authlib.common.errors import AuthlibBaseError
from authlib.integrations.base_client import MismatchingStateError, OAuthError
from authlib.integrations.starlette_client import OAuth
from joserfc.errors import JoseError
from starlette.requests import Request
from starlette.responses import Response

from app.config import Settings

METADATA_URL = "https://accounts.google.com/.well-known/openid-configuration"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"


class SignInError(Exception):
    """Sign-in did not complete. `reason` is a short code that is safe to log and show."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class GoogleGrant:
    """What Google returned for a completed sign-in."""

    sub: str
    email: str
    email_verified: bool
    scopes: frozenset[str]
    refresh_token: str | None = field(repr=False)


class GoogleOAuth:
    def __init__(
        self, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        client_kwargs: dict[str, object] = {
            "scope": f"openid email {CALENDAR_SCOPE}",
            "code_challenge_method": "S256",
            "timeout": 10,
        }
        if transport is not None:  # tests replace the network
            client_kwargs["transport"] = transport
        self._redirect_uri = settings.google_redirect_uri
        self._client = OAuth().register(
            "google",
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret.get_secret_value(),
            server_metadata_url=METADATA_URL,
            client_kwargs=client_kwargs,
        )

    async def redirect_to_google(self, request: Request) -> Response:
        try:
            # offline + consent makes Google return a refresh token every time.
            response: Response = await self._client.authorize_redirect(
                request, self._redirect_uri, access_type="offline", prompt="consent"
            )
        except (httpx2.HTTPError, AuthlibBaseError):
            raise SignInError("sign_in_failed") from None
        return response

    async def complete_sign_in(self, request: Request) -> GoogleGrant:
        try:
            token = await self._client.authorize_access_token(request)
        except MismatchingStateError:
            raise SignInError("invalid_state") from None
        except OAuthError as error:
            denied = error.error == "access_denied"
            raise SignInError("access_denied" if denied else "sign_in_failed") from None
        except (httpx2.HTTPError, AuthlibBaseError, JoseError, ValueError):
            raise SignInError("sign_in_failed") from None

        claims = token.get("userinfo")
        if not claims or not claims.get("sub") or not claims.get("email"):
            raise SignInError("sign_in_failed")
        return GoogleGrant(
            sub=claims["sub"],
            email=claims["email"],
            email_verified=claims.get("email_verified") is True,
            scopes=frozenset(token.get("scope", "").split()),
            refresh_token=token.get("refresh_token"),
        )
