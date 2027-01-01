"""The demo_questions table."""

from datetime import datetime

from sqlalchemy import Identity, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DemoQuestion(Base):
    """Counts a visitor's question for a day. Its text is not stored."""

    __tablename__ = "demo_questions"

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    # A keyed hash of the visitor's address, never the address itself.
    visitor: Mapped[str]
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), index=True)
