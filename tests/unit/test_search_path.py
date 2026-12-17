"""Unit tests for the migration search_path and its extra schemas."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

import pytest
from alembic.config import Config
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

from alembic_gauntlet import MigrationTestBase, run_alembic_downgrade, run_alembic_upgrade
from alembic_gauntlet.utils.migrations import _format_search_path


@pytest.mark.unit
@pytest.mark.parametrize(
    ("target_schema", "extra", "expected"),
    [
        ("test_mig_x", (), '"test_mig_x"'),
        ("test_mig_x", ("public",), '"test_mig_x", "public"'),
        ("test_mig_x", ["public", "extensions"], '"test_mig_x", "public", "extensions"'),
        ("Test_Mig", ("Public",), '"Test_Mig", "Public"'),
        ('we"ird', (), '"we""ird"'),
    ],
)
def test__format_search_path__quotes_each_schema_target_first(
    target_schema: str, extra: tuple[str, ...] | list[str], expected: str
) -> None:
    assert _format_search_path(target_schema, extra) == expected


@pytest.mark.unit
def test__migration_test_base__search_path_extra__defaults_to_empty() -> None:
    assert MigrationTestBase.migration_search_path_extra == ()


@pytest.mark.unit
@pytest.mark.parametrize("runner", [run_alembic_upgrade, run_alembic_downgrade])
async def test__runner__search_path_extra_is_a_string__raises_before_connecting(
    runner: Callable[..., Awaitable[None]],
) -> None:
    # Arrange - nothing listens on port 1, so a connection attempt would fail differently
    engine = create_async_engine("postgresql+asyncpg://user:pass@127.0.0.1:1/db", poolclass=NullPool)

    # Act & Assert
    with pytest.raises(
        TypeError, match="search_path_extra must be a sequence of schema names, got the string 'public'"
    ):
        await runner(engine, Config(), target_schema="test_mig_x", search_path_extra="public")
