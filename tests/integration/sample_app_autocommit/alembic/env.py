"""Alembic env.py for the migrations that leave the transaction (issue #72).

In ``migration_transaction_mode = "alembic"`` nothing may run on the injected connection
before ``context.configure()``: the first statement would begin a transaction, and Alembic
would leave it to the caller. The runner has set ``search_path`` already. In the default
mode the connection arrives inside the runner's transaction, and ``SET LOCAL`` is needed.
"""

from __future__ import annotations

import asyncio
import os

from alembic import context
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from tests.integration.sample_app_autocommit.models import Base

config = context.config

target_schema: str = config.attributes.get("target_schema") or os.getenv("MIGRATION_SCHEMA", "public")

target_metadata = Base.metadata


def do_run_migrations(connection: Connection) -> None:
    if connection.in_transaction():
        connection.execute(text(f'SET LOCAL search_path TO "{target_schema}"'))

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=target_schema,
        include_schemas=False,
        transaction_per_migration=config.attributes.get("transaction_per_migration", False),
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    url = config.get_main_option("sqlalchemy.url", "")
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as conn:
        await conn.run_sync(do_run_migrations)
    await engine.dispose()


if config.attributes.get("connection") is not None:
    do_run_migrations(config.attributes["connection"])
else:
    asyncio.run(run_migrations_online())
