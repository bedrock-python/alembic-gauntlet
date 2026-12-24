"""Integration tests: the drift test with the comparison options of env.py.

The models in ``sample_app_env_options`` differ from its one revision in a column length, a
server default and a table only the migration has. Its ``env.py`` passes
``config.attributes["compare_options"]`` to ``context.configure()``.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator
from pathlib import Path
from typing import Any, Literal

import pytest
from alembic.config import Config
from sqlalchemy import Column, Integer, MetaData, Table, text
from sqlalchemy.ext.asyncio import AsyncEngine

from alembic_gauntlet import MigrationTestBase, create_isolated_migration_schema
from alembic_gauntlet.testing import MigrationConsistencyMixin
from tests.integration.sample_app_env_options.models import Base

_SAMPLE_APP = Path(__file__).parent / "sample_app_env_options"


def _config(**compare_options: Any) -> Config:
    config = Config(str(_SAMPLE_APP / "alembic.ini"))
    config.set_main_option("script_location", str(_SAMPLE_APP / "alembic"))
    config.attributes["compare_options"] = compare_options
    return config


def _no_staging_object(_object: Any, name: str | None, type_: str, _reflected: bool, _compare_to: Any) -> bool:
    return not (type_ == "table" and str(name).startswith("staging_"))


def _no_staging_name(name: str | None, type_: str, _parent_names: Any) -> bool:
    return not (type_ == "table" and str(name).startswith("staging_"))


class _EnvOptions(MigrationConsistencyMixin):
    migration_diff_use_env_options = True


@pytest.fixture
async def schema(migration_db_url: str) -> AsyncGenerator[str, None]:
    async for schema in create_isolated_migration_schema(migration_db_url):
        yield schema


async def _drift(
    config: Config, engine: AsyncEngine, schema: str, metadata: MetaData = Base.metadata, **attributes: Any
) -> str:
    case = type("Case", (_EnvOptions,), attributes)()
    with pytest.raises(AssertionError, match="Database schema is out of sync") as excinfo:
        await case.test_migrations_up_to_date(config, engine, schema, metadata)
    return str(excinfo.value)


@pytest.mark.integration
async def test__default__env_options_ignored(migration_engine: AsyncEngine, schema: str) -> None:
    config = _config(include_object=_no_staging_object)

    message = await _drift(config, migration_engine, schema, migration_diff_use_env_options=False)

    assert "staging_users" in message


@pytest.mark.integration
@pytest.mark.parametrize("mode", ["outer", "alembic"])
@pytest.mark.parametrize(
    "table_filter", [{"include_object": _no_staging_object}, {"include_name": _no_staging_name}], ids=["object", "name"]
)
async def test__env_options__type_and_table_filters_apply(
    migration_engine: AsyncEngine, schema: str, table_filter: dict[str, Any], mode: Literal["outer", "alembic"]
) -> None:
    case = type("Case", (_EnvOptions,), {"migration_transaction_mode": mode})()

    await case.test_migrations_up_to_date(
        _config(compare_type=False, **table_filter), migration_engine, schema, Base.metadata
    )


@pytest.mark.integration
async def test__env_options__drift_env_py_does_not_exclude__reported(
    migration_engine: AsyncEngine, schema: str
) -> None:
    message = await _drift(_config(compare_type=True), migration_engine, schema)

    assert "modify_type" in message
    assert "remove_table" in message
    assert "staging_users" in message
    assert "modify_default" not in message


@pytest.mark.integration
@pytest.mark.parametrize(
    ("env_value", "attribute"),
    [(True, False), (False, True), (lambda *_args: True, False), (lambda *_args: True, True)],
    ids=["env", "attribute", "env-callable", "env-callable-and-attribute"],
)
async def test__env_options__server_default_on_in_env_or_attribute__reported(
    migration_engine: AsyncEngine, schema: str, env_value: Any, attribute: bool
) -> None:
    config = _config(compare_server_default=env_value)

    message = await _drift(config, migration_engine, schema, migration_diff_compare_server_default=attribute)

    assert "modify_default" in message


@pytest.mark.integration
async def test__env_options__callable_server_default_and_attribute__callable_decides(
    migration_engine: AsyncEngine, schema: str
) -> None:
    config = _config(compare_type=False, include_object=_no_staging_object, compare_server_default=lambda *_args: False)

    class Case(_EnvOptions):
        migration_diff_compare_server_default = True

    await Case().test_migrations_up_to_date(config, migration_engine, schema, Base.metadata)


@pytest.mark.integration
async def test__env_options__custom_version_table__not_reported(migration_engine: AsyncEngine, schema: str) -> None:
    config = _config(compare_type=False, include_object=_no_staging_object, version_table="app_versions")

    await _EnvOptions().test_migrations_up_to_date(config, migration_engine, schema, Base.metadata)


@pytest.fixture
async def other_schemas(migration_engine: AsyncEngine) -> AsyncGenerator[None, None]:
    # A schema the models use, one of a test running in parallel, and a table visible in public.
    async with migration_engine.begin() as conn:
        for name in ("reporting", "test_mig_parallel"):
            await conn.execute(text(f"CREATE SCHEMA {name}"))
            await conn.execute(text(f"CREATE TABLE {name}.totals (id integer PRIMARY KEY)"))
        await conn.execute(text("CREATE TABLE public.leftover (id integer PRIMARY KEY)"))
    yield
    async with migration_engine.begin() as conn:
        await conn.execute(text("DROP TABLE public.leftover"))
        await conn.execute(text("DROP SCHEMA reporting, test_mig_parallel CASCADE"))


@pytest.mark.integration
@pytest.mark.usefixtures("other_schemas")
async def test__env_options__include_schemas__isolated_schema_compared_once_parallel_ones_never(
    migration_engine: AsyncEngine, schema: str
) -> None:
    config = _config(compare_type=False, include_object=_no_staging_object, include_schemas=True)
    metadata = MetaData()
    for table in Base.metadata.tables.values():
        table.to_metadata(metadata)
    Table("totals", metadata, Column("id", Integer, primary_key=True), schema="reporting")

    class Case(_EnvOptions):
        migration_search_path_extra = ("public",)

    await Case().test_migrations_up_to_date(config, migration_engine, schema, metadata)

    # The reporting schema is compared: without the model its table is drift.
    message = await _drift(config, migration_engine, schema)
    assert "totals" in message
    assert "schema='reporting'" in message
    assert "test_mig_" not in message


@pytest.mark.integration
async def test__env_options__env_py_does_not_run_migrations__raises(migration_engine: AsyncEngine, schema: str) -> None:
    config = _config()
    config.attributes["run_migrations"] = False

    with pytest.raises(RuntimeError, match=r"env.py did not call context.run_migrations\(\)"):
        await _EnvOptions().test_migrations_up_to_date(config, migration_engine, schema, Base.metadata)


@pytest.mark.integration
class TestEnvOptions(MigrationTestBase):
    """All seven tests pass with the options of env.py."""

    migration_diff_use_env_options = True

    @pytest.fixture
    def alembic_config(self) -> Config:
        return _config(compare_type=False, include_object=_no_staging_object)

    @pytest.fixture
    def orm_metadata(self) -> MetaData:
        return Base.metadata


@pytest.mark.integration
class TestEnvOptionsAlembicMode(TestEnvOptions):
    """The same with Alembic owning the transactions."""

    migration_transaction_mode = "alembic"
