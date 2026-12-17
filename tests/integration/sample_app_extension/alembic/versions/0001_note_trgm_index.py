"""Create note with a trigram index from pg_trgm, then tag with a citext column.

Revision ID: 0001
Revises:
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    op.create_table(
        "note",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="note_pkey"),
    )
    op.create_index(
        "note_body_trgm_idx", "note", ["body"], postgresql_using="gin", postgresql_ops={"body": "gin_trgm_ops"}
    )
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.create_table(
        "tag",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", postgresql.CITEXT(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="tag_pkey"),
    )


def downgrade() -> None:
    op.drop_table("tag")
    op.drop_index("note_body_trgm_idx", table_name="note")
    op.drop_table("note")
