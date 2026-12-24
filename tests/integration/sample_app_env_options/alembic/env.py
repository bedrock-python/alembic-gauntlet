"""Alembic env.py that takes its comparison options from the test.

Runs only on the connection alembic-gauntlet injects.
"""

from __future__ import annotations

from alembic import context
from sqlalchemy import text

config = context.config
connection = config.attributes["connection"]

if connection.in_transaction():
    schemas = (config.attributes["target_schema"], *config.attributes["search_path_extra"])
    search_path = ", ".join(f'"{schema}"' for schema in schemas)
    connection.execute(text(f"SET LOCAL search_path TO {search_path}"))

context.configure(
    connection=connection,
    version_table_schema=config.attributes["target_schema"],
    **config.attributes["compare_options"],
)

if config.attributes.get("run_migrations", True):
    with context.begin_transaction():
        context.run_migrations()
