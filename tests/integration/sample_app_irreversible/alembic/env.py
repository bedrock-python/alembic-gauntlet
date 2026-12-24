"""Alembic env.py for the history with irreversible old revisions. Runs only on the injected connection."""

from __future__ import annotations

from alembic import context
from sqlalchemy import text

config = context.config
connection = config.attributes["connection"]
target_schema: str = config.attributes["target_schema"]

if connection.in_transaction():
    connection.execute(text(f'SET LOCAL search_path TO "{target_schema}"'))

context.configure(connection=connection, version_table_schema=target_schema)

with context.begin_transaction():
    context.run_migrations()
