"""Unit tests for the migration transaction mode (issue #72)."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from types import SimpleNamespace
from typing import Any

import pytest
from alembic.config import Config
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from alembic_gauntlet import MigrationTestBase, run_alembic_downgrade, run_alembic_upgrade
from alembic_gauntlet.testing import consistency_mixin


@pytest.mark.unit
def test__migration_test_base__transaction_mode__defaults_to_outer() -> None:
    assert MigrationTestBase.migration_transaction_mode == "outer"


@pytest.mark.unit
@pytest.mark.parametrize("runner", [run_alembic_upgrade, run_alembic_downgrade])
async def test__runner__unknown_transaction_mode__raises_before_connecting(
    runner: Callable[..., Awaitable[None]],
) -> None:
    # Arrange - nothing listens on port 1, so a connection attempt would fail differently
    engine = create_async_engine("postgresql+asyncpg://user:pass@127.0.0.1:1/db", poolclass=NullPool)

    # Act & Assert
    with pytest.raises(ValueError, match="transaction_mode must be 'outer' or 'alembic', got 'autocommit'"):
        await runner(engine, Config(), target_schema="test_mig_x", transaction_mode="autocommit")


@pytest.mark.unit
async def test__stairway__alembic_mode__passes_mode_to_every_run(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    modes: list[str] = []
    heads: set[str] = set()

    async def fake_upgrade(*args: Any, revision: str, transaction_mode: str, **kwargs: Any) -> None:
        modes.append(transaction_mode)
        heads.clear()
        heads.add(revision)

    async def fake_downgrade(*args: Any, revision: str, transaction_mode: str, **kwargs: Any) -> None:
        modes.append(transaction_mode)
        heads.clear()

    async def fake_heads(*args: Any, **kwargs: Any) -> set[str]:
        return set(heads)

    async def fake_version_table(*args: Any, transaction_mode: str, **kwargs: Any) -> str:
        modes.append(transaction_mode)
        return "alembic_version"

    monkeypatch.setattr(consistency_mixin, "get_all_revisions", lambda _config: ["0001", "0002"])
    monkeypatch.setattr(consistency_mixin, "ScriptDirectory", SimpleNamespace(from_config=lambda _config: None))
    monkeypatch.setattr(consistency_mixin, "_downgrade_target", lambda _script, revision: f"{revision}@-1")
    monkeypatch.setattr(consistency_mixin, "run_alembic_upgrade", fake_upgrade)
    monkeypatch.setattr(consistency_mixin, "run_alembic_downgrade", fake_downgrade)
    monkeypatch.setattr(consistency_mixin, "_get_current_heads", fake_heads)
    monkeypatch.setattr(consistency_mixin, "_read_version_table", fake_version_table)

    class TestMigrations(MigrationTestBase):
        migration_transaction_mode = "alembic"

    engine: AsyncEngine = create_async_engine("postgresql+asyncpg://user:pass@127.0.0.1:1/db", poolclass=NullPool)

    # Act
    await TestMigrations().test_stairway_upgrade_downgrade(Config(), engine, "test_mig_x")

    # Assert
    assert modes == ["alembic"] * 7
