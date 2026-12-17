"""Create t_b1x.

Revision ID: b1x
Revises: b1
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "b1x"
down_revision: str | None = "b1"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_b1x", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    op.drop_table("t_b1x")
