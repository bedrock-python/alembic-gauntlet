"""Integration tests: migrations that leave the transaction (issue #72).

The history in ``sample_app_autocommit/alembic/versions/concurrent`` builds indexes with
``CREATE INDEX CONCURRENTLY`` inside ``autocommit_block()``, the partitioned-table pattern
from the issue among them. ``failing`` adds a revision that commits a table and then fails.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import MetaData, inspect, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from alembic_gauntlet import (
    MigrationTestBase,
    create_isolated_migration_schema,
    get_current_revision,
    run_alembic_upgrade,
)
from alembic_gauntlet.testing import MigrationSchemaMixin
from tests.integration.sample_app_autocommit.models import Base

_SAMPLE_APP = Path(__file__).parent / "sample_app_autocommit"


def _config(*variants: str) -> Config:
    config = Config(str(_SAMPLE_APP / "alembic.ini"))
    config.set_main_option("script_location", str(_SAMPLE_APP / "alembic"))
    versions = _SAMPLE_APP / "alembic" / "versions"
    config.set_main_option("version_locations", os.pathsep.join(str(versions / v) for v in variants))
    return config


async def _tables(engine: AsyncEngine, schema: str) -> set[str]:
    async with engine.connect() as conn:
        return set(await conn.run_sync(lambda sc: inspect(sc).get_table_names(schema=schema)))


async def _search_path(engine: AsyncEngine) -> str | None:
    async with engine.connect() as conn:
        return await conn.scalar(text("SHOW search_path"))


@pytest.mark.integration
class TestAlembicTransactionMode(MigrationTestBase):
    """All seven tests pass on a history with autocommit blocks once Alembic owns the transactions."""

    migration_transaction_mode = "alembic"
    migration_diff_ignore_tables = ["events_p1"]
    allowed_index_prefixes = ["ix_"]

    @pytest.fixture
    def alembic_config(self) -> Config:
        return _config("concurrent")

    @pytest.fixture
    def orm_metadata(self) -> MetaData:
        return Base.metadata


@pytest.mark.integration
class TestAlembicTransactionModePerMigration(TestAlembicTransactionMode):
    """The same with ``transaction_per_migration=True`` in ``env.py``."""

    @pytest.fixture
    def alembic_config(self) -> Config:
        config = _config("concurrent")
        config.attributes["transaction_per_migration"] = True
        return config


@pytest.mark.integration
class TestOuterTransactionMode(MigrationSchemaMixin):
    """The default mode keeps one outer transaction, so ``autocommit_block()`` cannot run."""

    async def test_autocommit_block_fails(self, migration_engine: AsyncEngine, isolated_migration_schema: str) -> None:
        with pytest.raises(AssertionError) as excinfo:
            await run_alembic_upgrade(migration_engine, _config("concurrent"), target_schema=isolated_migration_schema)

        assert excinfo.traceback[-1].name == "autocommit_block"
        assert str(excinfo.traceback[-1].statement).strip() == "assert self._transaction is not None"


@pytest.mark.integration
async def test__alembic_mode__failed_migration__commits_up_to_failure_and_schema_is_dropped(
    migration_db_url: str, migration_engine: AsyncEngine
) -> None:
    schemas = create_isolated_migration_schema(migration_db_url)
    schema = await anext(schemas)

    with pytest.raises(DBAPIError, match="division by zero"):
        await run_alembic_upgrade(
            migration_engine, _config("concurrent", "failing"), target_schema=schema, transaction_mode="alembic"
        )

    assert await get_current_revision(migration_engine, target_schema=schema) == "0003"
    assert "audit_log" in await _tables(migration_engine, schema)

    await schemas.aclose()

    async with migration_engine.connect() as conn:
        found = await conn.scalar(text("SELECT count(*) FROM pg_namespace WHERE nspname = :s"), {"s": schema})
    assert found == 0


@pytest.mark.integration
async def test__alembic_mode__pooled_engine__search_path_does_not_leak(migration_db_url: str) -> None:
    engine = create_async_engine(migration_db_url, pool_size=1, max_overflow=0)
    try:
        default_path = await _search_path(engine)

        async for schema in create_isolated_migration_schema(migration_db_url):
            await run_alembic_upgrade(engine, _config("concurrent"), target_schema=schema, transaction_mode="alembic")

        assert await _search_path(engine) == default_path
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test__alembic_mode__pooled_engine_failed_migration__search_path_does_not_leak(migration_db_url: str) -> None:
    engine = create_async_engine(migration_db_url, pool_size=1, max_overflow=0)
    try:
        default_path = await _search_path(engine)

        async for schema in create_isolated_migration_schema(migration_db_url):
            with pytest.raises(DBAPIError, match="division by zero"):
                await run_alembic_upgrade(
                    engine, _config("concurrent", "failing"), target_schema=schema, transaction_mode="alembic"
                )

        assert await _search_path(engine) == default_path
    finally:
        await engine.dispose()


@pytest.mark.integration
async def test__alembic_mode__env_py_runs_statement_before_configure__migrations_still_applied(
    migration_db_url: str, migration_engine: AsyncEngine
) -> None:
    # Arrange - this env.py runs SET search_path before configure(), so Alembic takes the
    # transaction for the caller's and never commits it
    sample_app = Path(__file__).parent / "sample_app"
    config = Config(str(sample_app / "alembic.ini"))
    config.set_main_option("script_location", str(sample_app / "alembic"))

    async for schema in create_isolated_migration_schema(migration_db_url):
        # Act
        await run_alembic_upgrade(migration_engine, config, target_schema=schema, transaction_mode="alembic")

        # Assert
        assert await get_current_revision(migration_engine, target_schema=schema) == "b2c3d4e5f6a1"
