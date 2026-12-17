"""Create t_d.

Revision ID: d
Revises: m2
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "d"
down_revision: str | None = "m2"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_d", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    op.drop_table("t_d")
