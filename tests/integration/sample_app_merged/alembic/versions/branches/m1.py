"""Merge b1x, b2, b3 and create t_m1.

Revision ID: m1
Revises: b1x, b2, b3
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "m1"
down_revision: tuple[str, ...] = ("b1x", "b2", "b3")
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_m1", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    op.drop_table("t_m1")
