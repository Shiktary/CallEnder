"""Encryption for secrets stored in the database (Google refresh tokens)."""

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr


class TokenDecryptionError(Exception):
    """The stored value was encrypted with another key or has been altered."""


class TokenCipher:
    """Authenticated symmetric encryption (Fernet)."""

    def __init__(self, key: SecretStr) -> None:
        # Raises ValueError unless the key is 32 URL-safe base64-encoded bytes.
        self._fernet = Fernet(key.get_secret_value())

    def encrypt(self, plaintext: str) -> bytes:
        return self._fernet.encrypt(plaintext.encode())

    def decrypt(self, ciphertext: bytes) -> str:
        try:
            return self._fernet.decrypt(ciphertext).decode()
        except InvalidToken:
            raise TokenDecryptionError("Could not decrypt the stored token") from None
