"""Tests for encryption, configuration of secrets, and log filtering."""

import logging

import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.core.logging import HideQueryStrings
from app.core.security import DecryptionError, TokenCipher

URL = "postgresql+psycopg://unused:unused@localhost/unused"


def make_cipher() -> TokenCipher:
    return TokenCipher(SecretStr(Fernet.generate_key().decode()))


def test_encrypted_values_need_the_same_key() -> None:
    cipher = make_cipher()
    encrypted = cipher.encrypt("private")

    assert "private" not in encrypted
    assert cipher.decrypt(encrypted) == "private"
    with pytest.raises(DecryptionError):
        make_cipher().decrypt(encrypted)


def test_malformed_encryption_key_stops_startup_without_being_printed() -> None:
    with pytest.raises(ValidationError, match="must be a Fernet key") as error:
        Settings(
            _env_file=None,
            app_env="test",
            database_url=URL,
            token_encryption_key="malformed-key",
        )

    assert "malformed-key" not in str(error.value)


def test_access_log_leaves_out_query_strings() -> None:
    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        __file__,
        1,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:1", "GET", "/auth/github/callback?code=private", "1.1", 302),
        None,
    )

    assert HideQueryStrings().filter(record)
    assert record.getMessage().endswith('"GET /auth/github/callback HTTP/1.1" 302')
