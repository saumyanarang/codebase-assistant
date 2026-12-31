"""Application settings, read from environment variables and the root .env file."""

from pathlib import Path
from typing import Literal

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# backend/app/core/config.py -> three levels above core/ is the project root.
ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    """Validated configuration. Real environment variables override .env values."""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        # .env also lists settings that later tasks will start using.
        extra="ignore",
        # Validation errors must not print the rejected value: it may be a secret.
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test", "production"]
    # Contains a password. SecretStr shows as ********** if printed or logged.
    database_url: SecretStr

    @field_validator("database_url")
    @classmethod
    def require_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        """Reject plain postgresql:// URLs, which select a driver we don't install."""
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("must start with postgresql+psycopg://")
        return value
