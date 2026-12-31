"""Application settings, read from environment variables and the root .env file."""

from pathlib import Path
from typing import Literal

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
