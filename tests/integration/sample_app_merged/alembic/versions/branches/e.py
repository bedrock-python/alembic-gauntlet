"""Create t_e.

Revision ID: e
Revises: b1x
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "e"
down_revision: str | None = "b1x"
branch_labels: str | None = None
depends_on: str | None = None


def upgrade() -> None:
    op.create_table("t_e", sa.Column("id", sa.Integer(), primary_key=True))


def downgrade() -> None:
    op.drop_table("t_e")
