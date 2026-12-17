"""Merge b1, b2 and create t_m.

Revision ID: m
Revises: b1, b2
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "m"
down_revision: tuple[str, ...] = ("b1", "b2")
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_m", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    op.drop_table("t_m")
