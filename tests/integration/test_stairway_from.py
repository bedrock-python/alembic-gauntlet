"""Integration tests: starting the stairway and the full downgrade above broken old downgrades.

The history in ``sample_app_irreversible`` has a branchpoint and a merge: ``a``, then ``b1`` and
``b2`` off it, ``m`` merging both, and ``c``. The downgrades of ``a``, ``b1`` and ``b2`` raise.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
from alembic.config import Config
from alembic.util.exc import CommandError
from sqlalchemy import Column, Integer, MetaData, Table, inspect
from sqlalchemy.ext.asyncio import AsyncEngine

from alembic_gauntlet import MigrationTestBase, create_isolated_migration_schema
from alembic_gauntlet.testing import MigrationConsistencyMixin

_SAMPLE_APP = Path(__file__).parent / "sample_app_irreversible"


def _config() -> Config:
    config = Config(str(_SAMPLE_APP / "alembic.ini"))
    config.set_main_option("script_location", str(_SAMPLE_APP / "alembic"))
    return config


def _consistency(start: str | None) -> MigrationConsistencyMixin:
    class Consistency(MigrationConsistencyMixin):
        migration_stairway_from = start

    return Consistency()


async def _tables(engine: AsyncEngine, schema: str) -> set[str]:
    async with engine.connect() as conn:
        return set(await conn.run_sync(lambda sc: inspect(sc).get_table_names(schema=schema)))


@pytest.fixture
async def schema(migration_db_url: str) -> AsyncGenerator[str, None]:
    async for schema in create_isolated_migration_schema(migration_db_url):
        yield schema


@pytest.mark.integration
class TestStairwayFromMerge(MigrationTestBase):
    """All seven tests pass when the stairway starts at the first reversible revision, a merge."""

    migration_stairway_from = "m"

    @pytest.fixture
    def alembic_config(self) -> Config:
        return _config()

    @pytest.fixture
    def orm_metadata(self) -> MetaData:
        metadata = MetaData()
        for revision in ("a", "b1", "b2", "m", "c"):
            Table(f"t_{revision}", metadata, Column("id", Integer, primary_key=True))
        return metadata


@pytest.mark.integration
class TestStairwayFromMergeAlembicMode(TestStairwayFromMerge):
    """The same with Alembic owning the transactions."""

    migration_transaction_mode = "alembic"


@pytest.mark.integration
class TestStairwayFromHead(TestStairwayFromMerge):
    """``head`` tests the newest revision alone."""

    migration_stairway_from = "head"


@pytest.mark.integration
@pytest.mark.parametrize(
    ("start", "tables"),
    [("m", {"alembic_version", "t_a", "t_b1", "t_b2"}), ("c", {"alembic_version", "t_a", "t_b1", "t_b2", "t_m"})],
)
async def test__downgrade_all__start_set__ancestors_stay_applied(
    migration_engine: AsyncEngine, schema: str, start: str, tables: set[str]
) -> None:
    await _consistency(start).test_downgrade_all_the_way(_config(), migration_engine, schema)

    assert await _tables(migration_engine, schema) == tables


@pytest.mark.integration
@pytest.mark.parametrize(
    ("start", "failing"),
    [
        pytest.param(None, "a", id="default"),
        # b2 is not an ancestor of b1, so it is still tested.
        pytest.param("b1", "b[12]", id="sibling-branch"),
    ],
)
async def test__stairway__broken_downgrade_not_below_start__raises(
    migration_engine: AsyncEngine, schema: str, start: str | None, failing: str
) -> None:
    with pytest.raises(NotImplementedError, match=f"^{failing} cannot be downgraded$"):
        await _consistency(start).test_stairway_upgrade_downgrade(_config(), migration_engine, schema)


@pytest.mark.integration
async def test__downgrade_all__default_start__broken_old_downgrade_raises(
    migration_engine: AsyncEngine, schema: str
) -> None:
    with pytest.raises(NotImplementedError, match="cannot be downgraded"):
        await _consistency(None).test_downgrade_all_the_way(_config(), migration_engine, schema)


@pytest.mark.integration
async def test__stairway__unknown_start__raises(migration_engine: AsyncEngine, schema: str) -> None:
    with pytest.raises(CommandError, match="Can't locate revision identified by 'nope'"):
        await _consistency("nope").test_stairway_upgrade_downgrade(_config(), migration_engine, schema)
