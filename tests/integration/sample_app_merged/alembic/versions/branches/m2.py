"""Merge c1, c2, e and create t_m2.

Revision ID: m2
Revises: c1, c2, e
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "m2"
down_revision: tuple[str, ...] = ("c1", "c2", "e")
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_m2", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    op.drop_table("t_m2")
