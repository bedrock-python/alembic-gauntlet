"""Index events.user_id without blocking writes to the partition.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13 00:00:01.000000
"""

from __future__ import annotations

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS ix_events_user_id ON ONLY events (user_id)")
    with op.get_context().autocommit_block():
        op.execute("CREATE INDEX CONCURRENTLY events_p1_user_id_idx ON events_p1 (user_id)")
    op.execute("ALTER INDEX ix_events_user_id ATTACH PARTITION events_p1_user_id_idx")


def downgrade() -> None:
    op.drop_index("ix_events_user_id", table_name="events")
