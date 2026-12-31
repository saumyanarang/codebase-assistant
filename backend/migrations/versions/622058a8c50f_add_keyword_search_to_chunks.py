"""add keyword search to chunks

Revision ID: 622058a8c50f
Revises: 04a5b7dcf3b2
Create Date: 2026-12-31 14:12:07.481643

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "622058a8c50f"
down_revision: str | Sequence[str] | None = "04a5b7dcf3b2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Written out here instead of imported from the model: a migration must keep doing
# the same thing even after the model changes.
SEARCH_VECTOR = (
    "setweight(to_tsvector('simple'::regconfig, regexp_replace(regexp_replace("
    r"coalesce(symbol, ''), '([a-z0-9])([A-Z])', '\1 \2', 'g'), "
    "'[^a-zA-Z0-9]+', ' ', 'g')), 'A') || "
    "setweight(to_tsvector('simple'::regconfig, regexp_replace(regexp_replace("
    r"content, '([a-z0-9])([A-Z])', '\1 \2', 'g'), "
    "'[^a-zA-Z0-9]+', ' ', 'g')), 'D')"
)


def upgrade() -> None:
    """Add words for keyword search, which PostgreSQL fills in from each chunk."""
    op.add_column(
        "chunks",
        sa.Column(
            "search_vector",
            postgresql.TSVECTOR(),
            sa.Computed(SEARCH_VECTOR, persisted=True),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_chunks_search_vector",
        "chunks",
        ["search_vector"],
        unique=False,
        postgresql_using="gin",
    )


def downgrade() -> None:
    """Remove the index and the column."""
    op.drop_index(
        "ix_chunks_search_vector", table_name="chunks", postgresql_using="gin"
    )
    op.drop_column("chunks", "search_vector")
