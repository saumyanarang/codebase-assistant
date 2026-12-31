"""The users table."""

from typing import TYPE_CHECKING

from sqlalchemy import Identity
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.repo_access import RepoAccess


class User(TimestampMixin, Base):
    """A person who has logged in with GitHub."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    # GitHub's permanent ID. This, not the login, decides who someone is.
    github_id: Mapped[int] = mapped_column(unique=True)
    # For display only: people can rename their account, and others can then
    # take the old name.
    github_login: Mapped[str]

    # lazy="raise" makes forgotten loading an obvious error: ask for related
    # rows in the query, for example with selectinload().
    repo_access: Mapped[list["RepoAccess"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="raise",
    )
