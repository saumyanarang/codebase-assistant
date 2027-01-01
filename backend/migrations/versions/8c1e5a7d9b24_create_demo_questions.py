"""create demo_questions

Revision ID: 8c1e5a7d9b24
Revises: 622058a8c50f
Create Date: 2027-01-01 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "8c1e5a7d9b24"
down_revision: str | Sequence[str] | None = "622058a8c50f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create the table that counts visitors' questions."""
    op.create_table(
        "demo_questions",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("visitor", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_demo_questions")),
    )
    op.create_index(
        op.f("ix_demo_questions_created_at"), "demo_questions", ["created_at"]
    )


def downgrade() -> None:
    """Drop the table."""
    op.drop_index(op.f("ix_demo_questions_created_at"), table_name="demo_questions")
    op.drop_table("demo_questions")
