"""The files table."""

from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Identity, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.chunk import Chunk


class File(TimestampMixin, Base):
    """A source file as it was when its repository was last indexed."""

    __tablename__ = "files"
    __table_args__ = (
        # Also serves lookups by repository, as repository_id comes first.
        UniqueConstraint("repository_id", "path"),
        CheckConstraint("line_count >= 0", name="line_count_not_negative"),
    )

    id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    repository_id: Mapped[int] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE")
    )
    # Relative to the repository root, with forward slashes.
    path: Mapped[str]
    # Fingerprint of the content. If it is unchanged, the file can be skipped.
    content_hash: Mapped[str]
    # Citations may not point past this line.
    line_count: Mapped[int]

    chunks: Mapped[list["Chunk"]] = relationship(
        back_populates="file",
        cascade="all, delete-orphan",
        passive_deletes=True,
        lazy="raise",
    )
