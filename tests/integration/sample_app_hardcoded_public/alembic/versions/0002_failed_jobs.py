"""Add a status and a column, the way histories that only ever run in public do.

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | None = None
depends_on: str | None = None

_COLUMNS = "SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = 'jobs'"


def upgrade() -> None:
    if "error" not in op.get_bind().scalars(sa.text(_COLUMNS)).all():
        op.add_column("jobs", sa.Column("error", sa.Text()))
    op.execute("ALTER TYPE public.job_status ADD VALUE 'failed'")
    op.execute("CREATE SCHEMA audit")


def downgrade() -> None:
    op.execute("DROP SCHEMA audit")
    op.execute("ALTER TYPE public.job_status RENAME TO job_status_old")
    op.execute("CREATE TYPE public.job_status AS ENUM ('new', 'done')")
    op.execute("ALTER TABLE public.jobs ALTER status TYPE public.job_status USING status::text::public.job_status")
    op.execute("DROP TYPE public.job_status_old")
    op.drop_column("jobs", "error")
