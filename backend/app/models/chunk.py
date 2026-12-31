"""The chunks table."""

from enum import StrEnum
from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, ForeignKey, Identity, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, text_enum

if TYPE_CHECKING:
    from app.models.file import File


class ChunkKind(StrEnum):
    """What a chunk of Python code contains."""

    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    # Code outside any function or class, such as imports and constants.
    MODULE = "module"


class Chunk(TimestampMixin, Base):
    """A piece of a file that is searched and cited as one unit."""

    __tablename__ = "chunks"
    __table_args__ = (
        # Chunks of a file never overlap, so no two start on the same line.
        # Also serves lookups by file, as file_id comes first.
        UniqueConstraint("file_id", "start_line"),
        CheckConstraint(
            "start_line >= 1 AND end_line >= start_line", name="valid_line_range"
        ),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    file_id: Mapped[int] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"))
    kind: Mapped[ChunkKind] = mapped_column(text_enum(ChunkKind, "kind"))
    # For example "Session.close". Empty for code outside functions and classes.
    symbol: Mapped[str | None]
    # Counted from 1, and both included, as editors and GitHub show them.
    start_line: Mapped[int]
    end_line: Mapped[int]
    content: Mapped[str]
    # Search compares this with every chunk of one repository. That is exact, and
    # fast at this size. An approximate index would only help with far more rows.
    embedding: Mapped[list[float]] = mapped_column(Vector(1024), deferred=True)

    file: Mapped["File"] = relationship(back_populates="chunks", lazy="raise")
