"""A stand-in for Google's OpenID Connect endpoints, served at the network layer.

Authlib's real state, PKCE and ID token checks run against it.
"""

import base64
import hashlib
import time
from urllib.parse import parse_qs

import httpx2
from joserfc import jwt
from joserfc.jwk import RSAKey

ISSUER = "https://accounts.google.com"
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"


class FakeGoogle:
    def __init__(self, client_id: str) -> None:
        self.client_id = client_id
        self.key = RSAKey.generate_key(2048, parameters={"kid": "fake"})
        self.signing_key = self.key
        # What the "user" does on the consent screen.
        self.sub = "google-123"
        self.email = "tester@example.com"
        self.email_verified = True
        self.granted_scope = (
            f"openid https://www.googleapis.com/auth/userinfo.email {CALENDAR_SCOPE}"
        )
        self.refresh_token: str | None = "fake-refresh-token"
        # Remembered from the authorization request.
        self.nonce = ""
        self.code_challenge = ""

    @property
    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handle)

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path == "/.well-known/openid-configuration":
            return httpx2.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "authorization_endpoint": f"{ISSUER}/authorize",
                    "token_endpoint": f"{ISSUER}/token",
                    "jwks_uri": f"{ISSUER}/jwks",
                    "id_token_signing_alg_values_supported": ["RS256"],
                },
            )
        if request.url.path == "/jwks":
            return httpx2.Response(200, json={"keys": [self.key.as_dict(private=False)]})
        if request.url.path == "/token":
            return self.token(request)
        return httpx2.Response(404)

    def token(self, request: httpx2.Request) -> httpx2.Response:
        form = parse_qs(request.content.decode())
        verifier = form.get("code_verifier", [""])[0]
        digest = hashlib.sha256(verifier.encode()).digest()
        if base64.urlsafe_b64encode(digest).rstrip(b"=").decode() != self.code_challenge:
            return httpx2.Response(400, json={"error": "invalid_grant"})

        now = int(time.time())
        id_token = jwt.encode(
            {"alg": "RS256", "kid": "fake"},
            {
                "iss": ISSUER,
                "aud": self.client_id,
                "sub": self.sub,
                "email": self.email,
                "email_verified": self.email_verified,
                "nonce": self.nonce,
                "iat": now,
                "exp": now + 300,
            },
            self.signing_key,
        )
        body = {
            "access_token": "fake-access-token",
            "token_type": "Bearer",
            "expires_in": 3600,
            "scope": self.granted_scope,
            "id_token": id_token,
        }
        if self.refresh_token:
            body["refresh_token"] = self.refresh_token
        return httpx2.Response(200, json=body)
