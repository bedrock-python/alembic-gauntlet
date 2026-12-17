"""Unit tests for the downgrade target the stairway and the full downgrade use."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

import pytest
from alembic.script import ScriptDirectory

from alembic_gauntlet.utils.migrations import _downgrade_target


def _script(down_revision: Any) -> ScriptDirectory:
    return cast(
        ScriptDirectory, SimpleNamespace(get_revision=lambda _rev: SimpleNamespace(down_revision=down_revision))
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("down_revision", "expected"),
    [
        (None, "m@-1"),
        ("b1", "m@-1"),
        (("b1", "b2"), "m@b1"),
        # Alembic before 1.12.1 keeps the list a merge script wrote.
        (["b1", "b2"], "m@b1"),
    ],
)
def test__downgrade_target__by_parents(down_revision: Any, expected: str) -> None:
    assert _downgrade_target(_script(down_revision), "m") == expected
