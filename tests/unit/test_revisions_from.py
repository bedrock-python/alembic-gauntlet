"""Unit tests for the revisions the stairway and the full downgrade test."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory
from alembic.util.exc import CommandError

from alembic_gauntlet import MigrationTestBase, get_all_revisions
from alembic_gauntlet.utils.migrations import _revisions_from

# x1 - x2 is a separate branch that c depends on.
_HISTORY: dict[str, tuple[str | tuple[str, ...] | None, str | None]] = {
    "a": (None, None),
    "b1": ("a", None),
    "b2": ("a", None),
    "m": (("b1", "b2"), None),
    "x1": (None, None),
    "x2": ("x1", None),
    "c": ("m", "x2"),
    "x3": ("x2", None),
}


@pytest.fixture
def config(tmp_path: Path) -> Config:
    versions = tmp_path / "versions"
    versions.mkdir()
    for revision, (down_revision, depends_on) in _HISTORY.items():
        (versions / f"{revision}.py").write_text(
            f"revision = {revision!r}\ndown_revision = {down_revision!r}\n"
            f"branch_labels = None\ndepends_on = {depends_on!r}\n"
        )
    config = Config()
    config.set_main_option("script_location", str(tmp_path))
    config.set_main_option("path_separator", "os")
    return config


@pytest.mark.unit
@pytest.mark.parametrize(
    ("start", "expected"),
    [
        (None, {"a", "b1", "b2", "m", "x1", "x2", "x3", "c"}),
        ("a", {"a", "b1", "b2", "m", "x1", "x2", "x3", "c"}),
        ("b1", {"b1", "b2", "m", "x1", "x2", "x3", "c"}),
        ("m", {"m", "x1", "x2", "x3", "c"}),
        ("c", {"c", "x3"}),
        ("x3", {"a", "b1", "b2", "m", "x3", "c"}),
    ],
)
def test__revisions_from__skips_ancestors_only_and_keeps_order(
    config: Config, start: str | None, expected: set[str]
) -> None:
    revisions = get_all_revisions(config)

    result = _revisions_from(ScriptDirectory.from_config(config), revisions, start)

    assert set(result) == expected
    assert result == sorted(result, key=revisions.index)


@pytest.mark.unit
def test__revisions_from__base__raises(config: Config) -> None:
    with pytest.raises(ValueError, match="migration_stairway_from must name a revision, got 'base'"):
        _revisions_from(ScriptDirectory.from_config(config), get_all_revisions(config), "base")


@pytest.mark.unit
def test__revisions_from__ambiguous_head__raises(config: Config) -> None:
    with pytest.raises(CommandError, match="Multiple head revisions"):
        _revisions_from(ScriptDirectory.from_config(config), get_all_revisions(config), "head")


@pytest.mark.unit
def test__migration_test_base__stairway_from__defaults_to_none() -> None:
    assert MigrationTestBase.migration_stairway_from is None
