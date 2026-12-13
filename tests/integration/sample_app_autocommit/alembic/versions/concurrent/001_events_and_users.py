"""Create the partitioned events table with one partition, and users.

Revision ID: 0001
Revises:
Create Date: 2026-12-13 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table(
        "events",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("user_id", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint("id", name="events_pkey"),
        postgresql_partition_by="RANGE (id)",
    )
    op.execute("CREATE TABLE events_p1 PARTITION OF events FOR VALUES FROM (0) TO (1000000)")
    op.create_table(
        "users",
        sa.Column("id", sa.BigInteger(), autoincrement=False, nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.PrimaryKeyConstraint("id", name="users_pkey"),
    )


def downgrade() -> None:
    op.drop_table("users")
    op.drop_table("events")
