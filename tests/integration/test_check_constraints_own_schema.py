"""Integration tests: the CHECK constraint test on models that name a schema of their own."""

from __future__ import annotations

from collections.abc import AsyncGenerator

import pytest
from sqlalchemy import CheckConstraint, Column, Integer, MetaData, Table, text
from sqlalchemy.exc import NoSuchTableError
from sqlalchemy.ext.asyncio import AsyncEngine

from alembic_gauntlet import create_isolated_migration_schema
from alembic_gauntlet.testing import MigrationConsistencyMixin
from tests.integration.test_env_options import _config


@pytest.fixture
async def schema(migration_db_url: str) -> AsyncGenerator[str, None]:
    """The isolated schema; the one revision creates ``users`` there."""
    async for schema in create_isolated_migration_schema(migration_db_url):
        yield schema


@pytest.fixture
async def own_schema(migration_db_url: str, migration_engine: AsyncEngine) -> AsyncGenerator[str, None]:
    """A schema the models name, with tables ``totals`` and ``users``."""
    async for name in create_isolated_migration_schema(migration_db_url):
        async with migration_engine.begin() as conn:
            for table in ("totals", "users"):
                columns = f"id integer PRIMARY KEY, CONSTRAINT chk_{table}_id CHECK (id > 0)"
                await conn.execute(text(f"CREATE TABLE {name}.{table} ({columns})"))
        yield name


def _table(metadata: MetaData, name: str, *constraints: str, schema: str | None = None) -> None:
    checks = [CheckConstraint("id > 0", name=constraint) for constraint in constraints]
    Table(name, metadata, Column("id", Integer, primary_key=True), *checks, schema=schema)


async def _check(engine: AsyncEngine, schema: str, metadata: MetaData) -> None:
    await MigrationConsistencyMixin().test_check_constraints_match(_config(), engine, schema, metadata)


@pytest.mark.integration
async def test__own_schema__table_is_looked_up_there(
    migration_engine: AsyncEngine, schema: str, own_schema: str
) -> None:
    metadata = MetaData()
    _table(metadata, "totals", "chk_totals_id", schema=own_schema)

    await _check(migration_engine, schema, metadata)


@pytest.mark.integration
async def test__own_schema__difference_names_the_schema(
    migration_engine: AsyncEngine, schema: str, own_schema: str
) -> None:
    metadata = MetaData()
    _table(metadata, "totals", "chk_totals_id", "chk_totals_forgotten", schema=own_schema)

    with pytest.raises(AssertionError, match=f"'chk_totals_forgotten' on table '{own_schema}.totals' is in the models"):
        await _check(migration_engine, schema, metadata)


@pytest.mark.integration
async def test__same_table_name_in_both_schemas__each_compared_with_its_own(
    migration_engine: AsyncEngine, schema: str, own_schema: str
) -> None:
    metadata = MetaData()
    _table(metadata, "users")
    _table(metadata, "users", "chk_users_id", schema=own_schema)

    await _check(migration_engine, schema, metadata)


@pytest.mark.integration
async def test__models_name_a_schema_the_migrations_do_not__isolated_schema_compared(
    migration_engine: AsyncEngine, schema: str, own_schema: str
) -> None:
    # MetaData(schema=...) over migrations with bare table names: users is in the isolated schema,
    # and a copy with other constraints is in the schema the models name.
    metadata = MetaData(schema=own_schema)
    _table(metadata, "users")

    await _check(migration_engine, schema, metadata)


@pytest.mark.integration
async def test__table_in_neither_schema__raises(migration_engine: AsyncEngine, schema: str, own_schema: str) -> None:
    metadata = MetaData()
    _table(metadata, "missing", schema=own_schema)

    with pytest.raises(NoSuchTableError, match="missing"):
        await _check(migration_engine, schema, metadata)
