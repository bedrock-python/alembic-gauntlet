"""Standard pytest fixtures for Alembic migration testing."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from alembic_gauntlet.utils.migrations import create_isolated_migration_database


@pytest.fixture
def alembic_config() -> Config:
    """Create an Alembic :class:`~alembic.config.Config` from ``alembic.ini``.

    Override this fixture in your test class to point to a different ``alembic.ini``::

        @pytest.fixture
        def alembic_config(self) -> Config:
            from pathlib import Path
            from alembic.config import Config
            ini = Path(__file__).parent.parent / "alembic.ini"
            return Config(str(ini))
    """
    return _create_alembic_config()


def _create_alembic_config(ini_path: Path = Path("alembic.ini")) -> Config:
    if not ini_path.exists():
        raise FileNotFoundError(
            f"alembic.ini not found at {ini_path.absolute()}. "
            "Run tests from the service root directory or override the 'alembic_config' fixture."
        )
    config = Config(str(ini_path))
    if not config.get_main_option("script_location"):
        config.set_main_option("script_location", "migrations")
    return config


@pytest.fixture
async def isolated_migration_db_url(request: pytest.FixtureRequest, migration_db_url: str) -> AsyncGenerator[str, None]:
    """DSN of the database the migrations run in.

    ``migration_db_url`` itself, unless the test class sets ``migration_isolation = "database"``:
    then an empty database on the same server, dropped after the test.
    """
    isolation = getattr(request.cls, "migration_isolation", "schema")
    if isolation == "schema":
        yield migration_db_url
    elif isolation == "database":
        async for url in create_isolated_migration_database(migration_db_url):
            yield url
    else:
        raise ValueError(f"migration_isolation must be 'schema' or 'database', got {isolation!r}.")


@pytest.fixture
async def migration_engine(isolated_migration_db_url: str) -> AsyncGenerator[AsyncEngine, None]:
    """Async engine with :class:`~sqlalchemy.pool.NullPool` for migration tests.

    NullPool prevents connection reuse between tests, which is important for
    schema isolation when running tests in parallel.

    Requires the ``migration_db_url`` fixture to be provided. Connects to the test's own database
    when the test class sets ``migration_isolation = "database"``.
    """
    engine = create_async_engine(isolated_migration_db_url, echo=False, poolclass=NullPool)
    try:
        yield engine
    finally:
        await engine.dispose()
