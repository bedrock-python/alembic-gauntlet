"""Integration tests: a database per test instead of a schema.

The second revision in ``sample_app_hardcoded_public`` names ``public`` in an ``ALTER TYPE`` and in
an ``information_schema`` guard, and creates a schema of its own.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import MetaData, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from alembic_gauntlet import (
    MigrationTestBase,
    create_isolated_migration_database,
    run_alembic_upgrade,
)
from alembic_gauntlet.testing import MigrationSchemaMixin
from tests.integration.sample_app_hardcoded_public.models import Base

_SAMPLE_APP = Path(__file__).parent / "sample_app_hardcoded_public"


def _config() -> Config:
    config = Config(str(_SAMPLE_APP / "alembic.ini"))
    config.set_main_option("script_location", str(_SAMPLE_APP / "alembic"))
    return config


async def _databases(migration_db_url: str) -> set[str]:
    engine = create_async_engine(migration_db_url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            return set(await conn.scalars(text("SELECT datname FROM pg_database")))
    finally:
        await engine.dispose()


@pytest.mark.integration
class TestDatabaseIsolation(MigrationTestBase):
    """All seven tests pass on a history that names ``public``."""

    migration_isolation = "database"

    @pytest.fixture
    def alembic_config(self) -> Config:
        return _config()

    @pytest.fixture
    def orm_metadata(self) -> MetaData:
        return Base.metadata


@pytest.mark.integration
class TestDatabaseIsolationAlembicMode(TestDatabaseIsolation):
    """The same with Alembic owning the transactions."""

    migration_transaction_mode = "alembic"


@pytest.mark.integration
class TestDatabasePreparedByOverride(TestDatabaseIsolation):
    """``isolated_migration_db_url`` can be overridden to prepare the new database."""

    @pytest.fixture
    async def isolated_migration_db_url(self, migration_db_url: str) -> AsyncGenerator[str, None]:
        async for url in create_isolated_migration_database(migration_db_url):
            engine = create_async_engine(url, poolclass=NullPool)
            async with engine.begin() as conn:
                await conn.execute(text("CREATE EXTENSION pg_trgm"))
            await engine.dispose()
            yield url

    async def test_extension_is_in_the_migrated_database(
        self, migration_engine: AsyncEngine, isolated_migration_schema: str
    ) -> None:
        async with migration_engine.connect() as conn:
            found = await conn.scalar(text("SELECT count(*) FROM pg_extension WHERE extname = 'pg_trgm'"))

        assert isolated_migration_schema == "public"
        assert found == 1


@pytest.mark.integration
class TestSchemaIsolation(MigrationSchemaMixin):
    """The default runs the same history in a schema, where ``public`` is another place."""

    async def test_history_that_names_public_fails(
        self, migration_engine: AsyncEngine, isolated_migration_schema: str
    ) -> None:
        with pytest.raises(ProgrammingError, match=r'type "public\.job_status" does not exist'):
            await run_alembic_upgrade(migration_engine, _config(), target_schema=isolated_migration_schema)

    async def test_engine_connects_to_migration_db_url(
        self, migration_engine: AsyncEngine, isolated_migration_db_url: str, migration_db_url: str
    ) -> None:
        assert isolated_migration_db_url == migration_db_url
        assert migration_engine.url == make_url(migration_db_url)


@pytest.mark.integration
class TestEngineOnSharedDatabase(MigrationSchemaMixin):
    """An engine built from ``migration_db_url`` would migrate ``public`` of the shared database."""

    migration_isolation = "database"

    @pytest.fixture
    async def migration_engine(self, migration_db_url: str) -> AsyncGenerator[AsyncEngine, None]:
        engine = create_async_engine(migration_db_url, poolclass=NullPool)
        yield engine
        await engine.dispose()

    def test_schema_fixture_raises(self, request: pytest.FixtureRequest) -> None:
        with pytest.raises(RuntimeError, match="build a custom migration_engine from the isolated_migration_db_url"):
            request.getfixturevalue("isolated_migration_schema")


@pytest.mark.integration
class TestOverrideNamesSharedDatabase(MigrationSchemaMixin):
    """So would an ``isolated_migration_db_url`` that returns ``migration_db_url``."""

    migration_isolation = "database"

    @pytest.fixture
    def isolated_migration_db_url(self, migration_db_url: str) -> str:
        return migration_db_url

    def test_schema_fixture_raises(self, request: pytest.FixtureRequest) -> None:
        with pytest.raises(RuntimeError, match="The engine has to connect to the test's own database"):
            request.getfixturevalue("isolated_migration_schema")


@pytest.mark.integration
class TestUnknownIsolation(MigrationSchemaMixin):
    """A misspelled mode is an error, not the default."""

    migration_isolation = "databse"  # type: ignore[assignment]

    def test_schema_fixture_raises(self, request: pytest.FixtureRequest) -> None:
        with pytest.raises(ValueError, match="migration_isolation must be 'schema' or 'database', got 'databse'"):
            request.getfixturevalue("isolated_migration_schema")


@pytest.mark.integration
async def test__create_isolated_migration_database__connection_left_open__still_dropped(migration_db_url: str) -> None:
    databases = create_isolated_migration_database(migration_db_url)
    url = await anext(databases)
    name = make_url(url).database
    assert name in await _databases(migration_db_url)

    engine = create_async_engine(url, poolclass=NullPool)
    leaked = await engine.connect()
    await leaked.execute(text("SELECT 1"))

    await databases.aclose()

    assert name not in await _databases(migration_db_url)
    await leaked.invalidate()
    await leaked.close()
    await engine.dispose()
