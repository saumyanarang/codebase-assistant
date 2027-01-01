"""The chunks table."""

from enum import StrEnum
from typing import TYPE_CHECKING

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    Computed,
    ForeignKey,
    Identity,
    Index,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, text_enum

if TYPE_CHECKING:
    from app.models.file import File


def _words(column: str) -> str:
    """Return SQL that turns code into separate words for keyword search.

    PostgreSQL's own rules are made for prose. They would keep "os.path.join" as
    one word. This splits at capital letters and at everything that is not a letter
    or digit. Questions are split the same way in services/retrieval.py.
    """
    spaced = rf"regexp_replace({column}, '([a-z0-9])([A-Z])', '\1 \2', 'g')"
    words = f"regexp_replace({spaced}, '[^a-zA-Z0-9]+', ' ', 'g')"
    return f"to_tsvector('simple'::regconfig, {words})"


# Weight A counts a match in the name for much more than one in the code.
SEARCH_VECTOR_SQL = (
    f"setweight({_words("coalesce(symbol, '')")}, 'A') || "
    f"setweight({_words('content')}, 'D')"
)


class ChunkKind(StrEnum):
    """What a chunk contains."""

    FUNCTION = "function"
    METHOD = "method"
    CLASS = "class"
    # Anything else: imports and constants, documents, configuration, and code in
    # languages that are not split into functions.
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
        Index("ix_chunks_search_vector", "search_vector", postgresql_using="gin"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    file_id: Mapped[int] = mapped_column(ForeignKey("files.id", ondelete="CASCADE"))
    kind: Mapped[ChunkKind] = mapped_column(text_enum(ChunkKind, "kind"))
    # For example "Session.close", or the heading in a document. Can be empty.
    symbol: Mapped[str | None]
    # Counted from 1, and both included, as editors and GitHub show them.
    start_line: Mapped[int]
    end_line: Mapped[int]
    content: Mapped[str]
    # Search compares this with every chunk of one repository. That is exact, and
    # fast at this size. An approximate index would only help with far more rows.
    embedding: Mapped[list[float]] = mapped_column(Vector(1024), deferred=True)
    # Filled in by PostgreSQL whenever a chunk is saved.
    search_vector: Mapped[str] = mapped_column(
        TSVECTOR, Computed(SEARCH_VECTOR_SQL, persisted=True), deferred=True
    )

    file: Mapped["File"] = relationship(back_populates="chunks", lazy="raise")
