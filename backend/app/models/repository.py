"""The repositories table."""

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Identity
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.repo_access import RepoAccess


class Repository(TimestampMixin, Base):
    """A GitHub repository, stored once however many users connect it."""

    __tablename__ = "repositories"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    # GitHub's permanent ID, which survives renames and transfers.
    github_id: Mapped[int] = mapped_column(unique=True)
    # "owner/name". Can change on GitHub, so it is not used as an identifier.
    full_name: Mapped[str]
    is_private: Mapped[bool]
    default_branch: Mapped[str]
    # The commit that the stored files and chunks come from. Empty until indexed.
    indexed_commit_sha: Mapped[str | None]
    indexed_at: Mapped[datetime | None]

    repo_access: Mapped[list["RepoAccess"]] = relationship(
        back_populates="repository",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="raise",
    )
