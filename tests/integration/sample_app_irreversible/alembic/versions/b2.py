"""Create t_b2.

Revision ID: b2
Revises: a
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "b2"
down_revision: str | None = "a"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_b2", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    raise NotImplementedError("b2 cannot be downgraded")
