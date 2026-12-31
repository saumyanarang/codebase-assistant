"""The repo_access table."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.repository import Repository
    from app.models.user import User


class RepoAccess(Base):
    """Records that a user may see a repository. No row means no access."""

    __tablename__ = "repo_access"

    # The two IDs together are the primary key, so a pair cannot be repeated.
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # The primary key is only efficient for lookups that start with user_id, so
    # finding everyone with access to a repository needs its own index.
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # When GitHub last confirmed this access, so that old rows can be rechecked.
    verified_at: Mapped[datetime] = mapped_column(server_default=func.now())

    user: Mapped["User"] = relationship(back_populates="repo_access", lazy="raise")
    repository: Mapped["Repository"] = relationship(
        back_populates="repo_access", lazy="raise"
    )
