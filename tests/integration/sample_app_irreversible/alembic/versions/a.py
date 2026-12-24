"""Create t_a.

Revision ID: a
Revises:
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "a"
down_revision: str | None = None
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_a", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    raise NotImplementedError("a cannot be downgraded")
