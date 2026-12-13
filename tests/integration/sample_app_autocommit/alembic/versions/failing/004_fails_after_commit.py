"""Commit a table, then fail: the half-applied state stays in the schema.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-13 00:00:03.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("audit_log", sa.Column("id", sa.BigInteger(), primary_key=True))
    with op.get_context().autocommit_block():
        pass
    op.execute("SELECT 1 / 0")


def downgrade() -> None:
    op.drop_table("audit_log")
