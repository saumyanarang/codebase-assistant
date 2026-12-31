"""Random tokens, hashing and encryption."""

import hashlib
import secrets

from cryptography.fernet import Fernet, InvalidToken
from pydantic import SecretStr


class DecryptionError(Exception):
    """A stored value cannot be read, usually because the key was changed."""


def new_token() -> str:
    """Return an unguessable, URL-safe random string (256 bits)."""
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """Hash a random token for storage.

    A plain fast hash is enough because the input is random. Passwords would
    need a slow one, since people choose guessable values.
    """
    return hashlib.sha256(token.encode()).hexdigest()


class TokenCipher:
    """Encrypts values we must be able to read again, such as GitHub tokens."""

    def __init__(self, key: SecretStr) -> None:
        self._fernet = Fernet(key.get_secret_value())

    def encrypt(self, value: str) -> str:
        return self._fernet.encrypt(value.encode()).decode()

    def decrypt(self, value: str) -> str:
        try:
            return self._fernet.decrypt(value.encode()).decode()
        except InvalidToken:
            raise DecryptionError("stored value cannot be decrypted") from None
