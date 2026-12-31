"""The messages table."""

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from sqlalchemy import CheckConstraint, ForeignKey, Identity, Index, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, text_enum

if TYPE_CHECKING:
    from app.models.conversation import Conversation


class MessageRole(StrEnum):
    """Who wrote a message."""

    USER = "user"
    ASSISTANT = "assistant"


class Message(Base):
    """A question or an answer. Messages are never edited."""

    __tablename__ = "messages"
    __table_args__ = (
        # Reads a conversation in order. IDs increase, so they give the order.
        Index("ix_messages_conversation_id_id", "conversation_id", "id"),
        CheckConstraint("jsonb_typeof(citations) = 'array'", name="citations_is_array"),
        CheckConstraint(
            "role = 'assistant' OR citations = '[]'::jsonb",
            name="only_answers_have_citations",
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    conversation_id: Mapped[int] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE")
    )
    role: Mapped[MessageRole] = mapped_column(text_enum(MessageRole, "role"))
    content: Mapped[str]
    # A copy of each cited path, line range and commit. It is not a link to
    # chunks, because re-indexing replaces those and old answers must survive.
    citations: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    conversation: Mapped["Conversation"] = relationship(
        back_populates="messages", lazy="raise"
    )
