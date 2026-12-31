"""The github_tokens table."""

from datetime import datetime

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class GitHubToken(TimestampMixin, Base):
    """The tokens that let us read GitHub as one user. Always encrypted."""

    __tablename__ = "github_tokens"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    access_token_encrypted: Mapped[str]
    # Empty if the GitHub App is set up to issue tokens that do not expire.
    access_token_expires_at: Mapped[datetime | None]
    refresh_token_encrypted: Mapped[str | None]
