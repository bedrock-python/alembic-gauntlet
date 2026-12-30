"""Integration tests: an env.py that passes its own ``version_table`` to ``context.configure()``."""

from __future__ import annotations

from typing import Any, ClassVar

import pytest
from alembic.config import Config
from sqlalchemy import Boolean, Column, Integer, MetaData, String, Table, text
from sqlalchemy.ext.asyncio import AsyncEngine

from alembic_gauntlet import (
    MigrationTestBase,
    create_isolated_migration_schema,
    get_current_revision,
    run_alembic_upgrade,
)
from tests.integration.test_env_options import _config


@pytest.mark.integration
class TestCustomVersionTable(MigrationTestBase):
    """All seven tests; the primary key Alembic names ``app_versions_pkc`` breaks no naming rule."""

    @pytest.fixture
    def alembic_config(self) -> Config:
        return _config(version_table="app_versions")

    @pytest.fixture
    def orm_metadata(self) -> MetaData:
        metadata = MetaData()
        Table(
            "users",
            metadata,
            Column("id", Integer, primary_key=True),
            Column("email", String(100), nullable=False),
            Column("is_active", Boolean, server_default=text("false"), nullable=False),
        )
        Table("staging_users", metadata, Column("id", Integer, primary_key=True))
        return metadata


@pytest.mark.integration
class TestCustomVersionTableAlembicMode(TestCustomVersionTable):
    """The same with Alembic owning the transactions."""

    migration_transaction_mode = "alembic"


@pytest.mark.integration
class TestCustomVersionTableEnvOptions(TestCustomVersionTable):
    """The same with the drift test comparing through ``env.py``."""

    migration_diff_use_env_options: ClassVar[bool] = True


@pytest.mark.integration
@pytest.mark.parametrize(
    ("options", "expected"), [({}, None), ({"version_table": "app_versions"}, "0001")], ids=["default", "custom"]
)
async def test__get_current_revision__version_table__read_from_the_named_table(
    migration_db_url: str, migration_engine: AsyncEngine, options: dict[str, Any], expected: str | None
) -> None:
    async for schema in create_isolated_migration_schema(migration_db_url):
        await run_alembic_upgrade(migration_engine, _config(version_table="app_versions"), target_schema=schema)

        assert await get_current_revision(migration_engine, target_schema=schema, **options) == expected
