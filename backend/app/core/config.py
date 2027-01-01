"""Application settings, read from environment variables and the root .env file."""

from pathlib import Path
from typing import Annotated, Literal

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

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

    # Who may sign in, as GitHub account numbers separated by commas. Numbers, because
    # a GitHub name can be given up and then taken by someone else. Empty means
    # everyone, which is only accepted outside production.
    allowed_github_ids: Annotated[frozenset[int], NoDecode] = frozenset()
    # What each user may do in 24 hours. The API keys' limits are shared by everyone.
    daily_question_limit: int = Field(default=50, ge=0)
    daily_index_limit: int = Field(default=10, ge=0)

    # The repository that visitors may ask about without signing in, as GitHub's number
    # for it. Without one, or if it is private, visitors cannot ask anything.
    demo_repository_id: int | None = Field(default=None, gt=0)
    # What visitors may ask in 24 hours: all of them together, and each of them. Groq's
    # free plan allows about 25 long questions a day, so this leaves some for users.
    demo_daily_limit: int = Field(default=15, ge=0)
    demo_visitor_limit: int = Field(default=5, ge=0)

    @field_validator("allowed_github_ids", mode="before")
    @classmethod
    def split_ids(cls, value: object) -> object:
        """Read "1, 2" as two numbers."""
        if isinstance(value, str):
            return [part.strip() for part in value.split(",") if part.strip()]
        return value

    @model_validator(mode="after")
    def require_invitations_in_production(self) -> "Settings":
        """Refuse to start a public server that would let anyone use our API keys."""
        if self.app_env == "production" and not self.allowed_github_ids:
            raise ValueError("ALLOWED_GITHUB_IDS must be set in production")
        return self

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

    def may_sign_in(self, github_id: int) -> bool:
        """Whether this GitHub account may use the application."""
        return not self.allowed_github_ids or github_id in self.allowed_github_ids

    @property
    def secure_cookies(self) -> bool:
        """Whether cookies need HTTPS. Local development uses plain HTTP."""
        return self.app_env == "production"
