"""Alembic env.py for the merged histories.

Runs only on the connection alembic-gauntlet injects. In the default transaction mode the
connection arrives inside the runner's transaction and ``SET LOCAL`` scopes the path to it;
in ``"alembic"`` mode the runner has set the path and nothing may run before ``configure()``.
"""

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
