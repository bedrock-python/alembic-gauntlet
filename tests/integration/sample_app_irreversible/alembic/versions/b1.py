"""Create t_b1.

Revision ID: b1
Revises: a
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "b1"
down_revision: str | None = "a"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_b1", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    raise NotImplementedError("b1 cannot be downgraded")
