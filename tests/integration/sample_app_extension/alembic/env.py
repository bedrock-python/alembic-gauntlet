"""Alembic env.py for the history that uses an extension installed in ``public``.

Runs only on the connection alembic-gauntlet injects. In the default transaction mode it
builds the ``search_path`` from ``target_schema`` and ``search_path_extra``; in ``"alembic"``
mode the runner has set the path and nothing may run before ``configure()``.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import text

config = context.config
connection = config.attributes["connection"]
target_schema: str = config.attributes["target_schema"]
search_path_extra: tuple[str, ...] = config.attributes.get("search_path_extra", ())

if connection.in_transaction():
    search_path = ", ".join(f'"{schema}"' for schema in (target_schema, *search_path_extra))
    connection.execute(text(f"SET LOCAL search_path TO {search_path}"))

context.configure(connection=connection, version_table_schema=target_schema)

with context.begin_transaction():
    context.run_migrations()
