"""Integration tests: histories with merge revisions.

``sample_app_merged/alembic/versions/merge`` has one branchpoint and one merge: ``a``, then
``b1`` and ``b2`` off it, then ``m`` merging both. ``branches`` has a branchpoint with three
branches, one of them two revisions long, merged by ``m1``; ``e`` branches off ``m1``'s first
parent ``b1x`` and stays applied while the stairway downgrades ``m1``. Then a second
branchpoint (``c1``, ``c2``), ``m2`` merging them with ``e``, and a plain revision ``d``. Every revision creates the
table ``t_<revision>``, the merges included, so the schema at head matches the metadata.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic.config import Config
from sqlalchemy import Column, Integer, MetaData, Table

from alembic_gauntlet import MigrationTestBase

_SAMPLE_APP = Path(__file__).parent / "sample_app_merged"


def _config(shape: str) -> Config:
    config = Config(str(_SAMPLE_APP / "alembic.ini"))
    config.set_main_option("script_location", str(_SAMPLE_APP / "alembic"))
    config.set_main_option("version_locations", str(_SAMPLE_APP / "alembic" / "versions" / shape))
    return config


def _metadata(*revisions: str) -> MetaData:
    metadata = MetaData()
    for revision in revisions:
        Table(f"t_{revision}", metadata, Column("id", Integer, primary_key=True))
    return metadata


@pytest.mark.integration
class TestMergedHistory(MigrationTestBase):
    """All seven tests pass on a history with a merge revision and a single head."""

    @pytest.fixture
    def alembic_config(self) -> Config:
        return _config("merge")

    @pytest.fixture
    def orm_metadata(self) -> MetaData:
        return _metadata("a", "b1", "b2", "m")


@pytest.mark.integration
class TestMergedHistoryAlembicMode(TestMergedHistory):
    """The same with Alembic owning the transactions."""

    migration_transaction_mode = "alembic"


@pytest.mark.integration
class TestThreeBranchesTwoMerges(MigrationTestBase):
    """All seven tests pass with a three-way branchpoint and two merges, one after the other."""

    @pytest.fixture
    def alembic_config(self) -> Config:
        return _config("branches")

    @pytest.fixture
    def orm_metadata(self) -> MetaData:
        return _metadata("a", "b1", "b1x", "b2", "b3", "m1", "c1", "c2", "e", "m2", "d")


@pytest.mark.integration
class TestThreeBranchesTwoMergesAlembicMode(TestThreeBranchesTwoMerges):
    """The same with Alembic owning the transactions."""

    migration_transaction_mode = "alembic"
