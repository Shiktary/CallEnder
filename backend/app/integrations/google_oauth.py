"""Google OAuth 2.0: sign-in, access token refresh and revocation.

Sign-in is the authorization code flow with PKCE and OpenID Connect, where Authlib
checks the state, the PKCE verifier, and the ID token's signature and nonce.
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
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
TIMEOUT_SECONDS = 10
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"


class SignInError(Exception):
    """Sign-in did not complete. `reason` is a short code that is safe to log and show."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class RefreshTokenRejectedError(Exception):
    """Google no longer accepts the refresh token: it expired or was revoked."""


class GoogleUnavailableError(Exception):
    """Google could not be reached, or did not give a usable answer."""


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
            "timeout": TIMEOUT_SECONDS,
        }
        if transport is not None:  # tests replace the network
            client_kwargs["transport"] = transport
        self._redirect_uri = settings.google_redirect_uri
        self._client_id = settings.google_client_id
        self._client_secret = settings.google_client_secret
        self._transport = transport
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

    async def refresh_access_token(self, refresh_token: str) -> str:
        response = await self._post(
            TOKEN_URL,
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": self._client_id,
                "client_secret": self._client_secret.get_secret_value(),
            },
        )
        if _error_code(response) == "invalid_grant":
            raise RefreshTokenRejectedError
        access_token = _json_object(response).get("access_token")
        if response.status_code != 200 or not isinstance(access_token, str):
            raise GoogleUnavailableError
        return access_token

    async def revoke(self, refresh_token: str) -> None:
        """Withdraw the user's grant. A token Google already dropped counts as done."""
        response = await self._post(REVOKE_URL, {"token": refresh_token})
        if response.status_code != 200 and _error_code(response) != "invalid_token":
            raise GoogleUnavailableError

    async def _post(self, url: str, form: dict[str, str]) -> httpx2.Response:
        try:
            async with httpx2.AsyncClient(
                transport=self._transport, timeout=TIMEOUT_SECONDS
            ) as client:
                return await client.post(url, data=form)
        except httpx2.HTTPError:
            # "from None": the original error holds the request, and so the token.
            raise GoogleUnavailableError from None


def _json_object(response: httpx2.Response) -> dict[str, object]:
    try:
        body = response.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def _error_code(response: httpx2.Response) -> object:
    return _json_object(response).get("error") if response.status_code == 400 else None
