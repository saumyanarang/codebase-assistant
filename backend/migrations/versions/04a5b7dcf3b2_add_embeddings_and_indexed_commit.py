"""add embeddings and indexed commit

Revision ID: 04a5b7dcf3b2
Revises: cb98a0afdf57
Create Date: 2026-12-31 13:59:10.345666

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector

# revision identifiers, used by Alembic.
revision: str = "04a5b7dcf3b2"
down_revision: str | Sequence[str] | None = "cb98a0afdf57"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Store a vector per chunk, and which commit is indexed."""
    # Teaches PostgreSQL the vector type. Neon includes it, but switched off.
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.add_column("chunks", sa.Column("embedding", Vector(1024), nullable=False))
    op.add_column(
        "repositories", sa.Column("indexed_commit_sha", sa.Text(), nullable=True)
    )
    op.add_column(
        "repositories",
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Remove the three columns."""
    op.drop_column("repositories", "indexed_at")
    op.drop_column("repositories", "indexed_commit_sha")
    op.drop_column("chunks", "embedding")
    # The extension stays: other schemas in the database may be using it.
