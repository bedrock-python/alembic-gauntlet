"""Integration tests: extra schemas on the migration search_path.

The history in ``sample_app_extension`` runs ``CREATE EXTENSION IF NOT EXISTS pg_trgm`` and
builds a ``gin_trgm_ops`` index, then does the same with citext and a ``citext`` column. With
both extensions already installed in ``public``, as they are after an application migrated
``public``, their objects are visible only with ``public`` on the path.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Literal

import pytest
from alembic.config import Config
from sqlalchemy import MetaData, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.ext.asyncio import AsyncEngine

from alembic_gauntlet import MigrationTestBase, create_isolated_migration_schema, run_alembic_upgrade
from tests.integration.sample_app_extension.models import Base

_SAMPLE_APP = Path(__file__).parent / "sample_app_extension"


def _config() -> Config:
    config = Config(str(_SAMPLE_APP / "alembic.ini"))
    config.set_main_option("script_location", str(_SAMPLE_APP / "alembic"))
    return config


@pytest.fixture
async def extensions_in_public(migration_engine: AsyncEngine) -> None:
    async with migration_engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm SCHEMA public"))
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS citext SCHEMA public"))


@pytest.fixture
async def schema(migration_db_url: str) -> AsyncGenerator[str, None]:
    async for schema in create_isolated_migration_schema(migration_db_url):
        yield schema


@pytest.mark.integration
@pytest.mark.usefixtures("extensions_in_public")
@pytest.mark.parametrize("mode", ["outer", "alembic"])
async def test__extension_in_public__default_search_path__operator_class_not_found(
    migration_engine: AsyncEngine, schema: str, mode: Literal["outer", "alembic"]
) -> None:
    with pytest.raises(ProgrammingError, match='operator class "gin_trgm_ops" does not exist'):
        await run_alembic_upgrade(migration_engine, _config(), target_schema=schema, transaction_mode=mode)


@pytest.mark.integration
@pytest.mark.usefixtures("extensions_in_public")
@pytest.mark.parametrize("mode", ["outer", "alembic"])
async def test__extension_in_public__public_on_search_path__upgrade_succeeds(
    migration_engine: AsyncEngine, schema: str, mode: Literal["outer", "alembic"]
) -> None:
    await run_alembic_upgrade(
        migration_engine, _config(), target_schema=schema, transaction_mode=mode, search_path_extra=["public"]
    )

    async with migration_engine.connect() as conn:
        found = await conn.scalar(
            text("SELECT count(*) FROM pg_indexes WHERE schemaname = :s AND indexname = 'note_body_trgm_idx'"),
            {"s": schema},
        )
    assert found == 1


@pytest.mark.integration
@pytest.mark.usefixtures("extensions_in_public")
# Off the drift test's path, the citext column reflects as an unknown "public.citext": a
# warning, and its type is never compared.
@pytest.mark.filterwarnings("error::sqlalchemy.exc.SAWarning")
class TestExtensionInPublic(MigrationTestBase):
    """All seven tests pass with ``public`` after the isolated schema."""

    migration_search_path_extra = ("public",)

    @pytest.fixture
    def alembic_config(self) -> Config:
        return _config()

    @pytest.fixture
    def orm_metadata(self) -> MetaData:
        return Base.metadata


@pytest.mark.integration
class TestExtensionInPublicAlembicMode(TestExtensionInPublic):
    """The same with Alembic owning the transactions."""

    migration_transaction_mode = "alembic"
