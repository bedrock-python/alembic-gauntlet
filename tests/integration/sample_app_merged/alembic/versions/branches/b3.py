"""Create t_b3.

Revision ID: b3
Revises: a
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "b3"
down_revision: str | None = "a"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_b3", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    op.drop_table("t_b3")
