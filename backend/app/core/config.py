"""Application settings, read from environment variables and the root .env file."""

from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet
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
        # Treat NAME= with nothing after it as if the line were missing.
        env_ignore_empty=True,
        # Validation errors must not print the rejected value: it may be a secret.
        hide_input_in_errors=True,
    )

    app_env: Literal["development", "test", "production"]
    # Contains a password. SecretStr shows as ********** if printed or logged.
    database_url: SecretStr

    # GitHub login is unavailable until all three secrets below are set.
    github_client_id: str | None = None
    github_client_secret: SecretStr | None = None
    github_callback_url: str = "http://localhost:8000/auth/github/callback"
    token_encryption_key: SecretStr | None = None
    # Where the browser goes after signing in. Will become the frontend's address.
    login_redirect_url: str = "/auth/me"

    # Voyage AI, which creates the embeddings. Only indexing and questions need it.
    voyage_api_key: SecretStr | None = None
    # Groq, which runs the model that writes the answers.
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-120b"

    @field_validator("database_url")
    @classmethod
    def require_psycopg_driver(cls, value: SecretStr) -> SecretStr:
        """Reject plain postgresql:// URLs, which select a driver we don't install."""
        if not value.get_secret_value().startswith("postgresql+psycopg://"):
            raise ValueError("must start with postgresql+psycopg://")
        return value

    @field_validator("token_encryption_key")
    @classmethod
    def require_fernet_key(cls, value: SecretStr | None) -> SecretStr | None:
        """Reject a malformed key at startup, not when the first user signs in."""
        if value is not None:
            try:
                Fernet(value.get_secret_value())
            except ValueError:
                raise ValueError(
                    "must be a Fernet key: see .env.example for how to create one"
                ) from None
        return value

    @property
    def secure_cookies(self) -> bool:
        """Whether cookies need HTTPS. Local development uses plain HTTP."""
        return self.app_env == "production"
