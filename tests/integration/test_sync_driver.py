"""Integration tests: the same tests on psycopg2, a driver with no async mode."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import Engine, make_url

from alembic_gauntlet import (
    MigrationTestBase,
    create_isolated_migration_schema,
    get_current_revision,
    run_alembic_downgrade,
    run_alembic_upgrade,
)
from tests.integration.sample_app_env_options.models import Base as EnvOptionsBase
from tests.integration.test_database_isolation import TestDatabaseIsolation as _DatabaseIsolation
from tests.integration.test_env_options import _config as _env_options_config
from tests.integration.test_env_options import _drift
from tests.integration.test_migration_base import TestSampleMigrations as _SampleMigrations
from tests.integration.test_transaction_mode_issue_72 import TestAlembicTransactionMode as _AlembicTransactionMode
from tests.integration.test_transaction_mode_issue_72 import _config as _autocommit_config


def _psycopg2_url(url: str) -> str:
    return make_url(url).set(drivername="postgresql+psycopg2").render_as_string(hide_password=False)


class _Psycopg2(MigrationTestBase):
    @pytest.fixture(scope="session")
    def migration_db_url(self, migration_db_url: str) -> str:
        return _psycopg2_url(migration_db_url)

    async def test_engine_is_a_plain_engine(self, migration_engine: Engine) -> None:
        assert isinstance(migration_engine, Engine)
        assert migration_engine.dialect.driver == "psycopg2"


@pytest.mark.integration
class TestSyncDriver(_Psycopg2, _SampleMigrations):
    """All seven tests, one outer transaction per run."""


@pytest.mark.integration
class TestSyncDriverAlembicMode(_Psycopg2, _AlembicTransactionMode):
    """All seven tests with Alembic owning the transactions, ``autocommit_block()`` included."""


@pytest.mark.integration
class TestSyncDriverDatabaseIsolation(_Psycopg2, _DatabaseIsolation):
    """All seven tests, each in a database of its own."""


@pytest.mark.integration
async def test__sync_engine__public_functions__upgrade_and_downgrade(migration_db_url: str) -> None:
    # Arrange
    url = _psycopg2_url(migration_db_url)
    engine = create_engine(url, pool_size=1, max_overflow=0)
    config = _autocommit_config("concurrent")

    try:
        with engine.connect() as conn:
            default_path = conn.scalar(text("SHOW search_path"))

        async for schema in create_isolated_migration_schema(url):
            # Act
            await run_alembic_upgrade(engine, config, target_schema=schema, transaction_mode="alembic")
            upgraded = await get_current_revision(engine, target_schema=schema)
            with engine.connect() as conn:
                tables = inspect(conn).get_table_names(schema=schema)
            await run_alembic_downgrade(engine, config, target_schema=schema, transaction_mode="alembic")

            # Assert
            assert upgraded is not None
            assert "events" in tables
            assert await get_current_revision(engine, target_schema=schema) is None

        with engine.connect() as conn:
            assert conn.scalar(text("SHOW search_path")) == default_path
            assert conn.scalar(text("SELECT count(*) FROM pg_namespace WHERE nspname = :s"), {"s": schema}) == 0
    finally:
        engine.dispose()


@pytest.mark.integration
async def test__sync_engine__drift_with_env_options__is_reported(migration_db_url: str) -> None:
    # Arrange
    url = _psycopg2_url(migration_db_url)
    engine = create_engine(url)
    try:
        async for schema in create_isolated_migration_schema(url):
            # Act
            message = await _drift(_env_options_config(compare_type=True), engine, schema, EnvOptionsBase.metadata)

            # Assert
            assert "modify_type" in message
    finally:
        engine.dispose()
