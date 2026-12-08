import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr

from app.crypto import TokenCipher, TokenDecryptionError


def new_cipher() -> TokenCipher:
    return TokenCipher(SecretStr(Fernet.generate_key().decode()))


def test_encrypted_token_can_be_decrypted() -> None:
    cipher = new_cipher()

    encrypted = cipher.encrypt("refresh-token-value")

    assert b"refresh-token-value" not in encrypted
    assert cipher.decrypt(encrypted) == "refresh-token-value"


def test_decrypting_with_the_wrong_key_fails() -> None:
    encrypted = new_cipher().encrypt("refresh-token-value")

    with pytest.raises(TokenDecryptionError):
        new_cipher().decrypt(encrypted)


def test_altered_ciphertext_is_rejected() -> None:
    cipher = new_cipher()
    encrypted = bytearray(cipher.encrypt("refresh-token-value"))
    encrypted[20] = ord("A") if encrypted[20] != ord("A") else ord("B")

    with pytest.raises(TokenDecryptionError):
        cipher.decrypt(bytes(encrypted))


def test_malformed_key_is_rejected() -> None:
    with pytest.raises(ValueError):
        TokenCipher(SecretStr("too-short"))
