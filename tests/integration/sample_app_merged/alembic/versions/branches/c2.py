"""Create t_c2.

Revision ID: c2
Revises: m1
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "c2"
down_revision: str | None = "m1"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_c2", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    op.drop_table("t_c2")
