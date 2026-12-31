"""The conversations table."""

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Identity, Index
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.message import Message


class Conversation(TimestampMixin, Base):
    """One user's questions and answers about one repository.

    Owning a conversation does not prove current access to the repository.
    Check repo_access before showing it, because access can be withdrawn.
    """

    __tablename__ = "conversations"
    __table_args__ = (
        # Lists one user's conversations about one repository.
        Index("ix_conversations_user_id_repository_id", "user_id", "repository_id"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str]

    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Message.id",
        lazy="raise",
    )
