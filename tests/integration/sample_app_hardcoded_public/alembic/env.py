"""Alembic env.py for the history that names public. Runs only on the injected connection."""

from __future__ import annotations

from alembic import context
from sqlalchemy import text

config = context.config
connection = config.attributes["connection"]
target_schema: str = config.attributes["target_schema"]

if target_schema != "public" and connection.in_transaction():
    connection.execute(text(f'SET LOCAL search_path TO "{target_schema}"'))

context.configure(
    connection=connection,
    version_table_schema=None if target_schema == "public" else target_schema,
)

with context.begin_transaction():
    context.run_migrations()
