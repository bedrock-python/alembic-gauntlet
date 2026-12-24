"""Schema isolation mixin for migration tests."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar, Literal

import pytest
from sqlalchemy.engine import make_url

from alembic_gauntlet.utils.migrations import create_isolated_migration_schema

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator


class MigrationSchemaMixin:
    """Provides the ``isolated_migration_schema`` fixture.

    Optional class attributes:
        - ``migration_isolation: "schema" | "database"``: ``"schema"`` (the default) gives each
          test a schema of its own in the database of ``migration_db_url``. ``"database"`` gives
          it an empty database on the same server and migrates ``public`` there, for histories
          that name ``public`` or other schemas themselves. The role then needs ``CREATEDB``.
    """

    migration_isolation: ClassVar[Literal["schema", "database"]] = "schema"

    @pytest.fixture
    def _has_own_database(self, request: pytest.FixtureRequest) -> bool:
        if self.migration_isolation == "schema":
            return False
        # The tests upgrade and downgrade public here, so an engine on any other database would
        # drop the tables somebody has there.
        own = make_url(request.getfixturevalue("isolated_migration_db_url")).database
        shared = make_url(request.getfixturevalue("migration_db_url")).database
        connected = request.getfixturevalue("migration_engine").url.database
        if own == shared or connected != own:
            raise RuntimeError(
                f"migration_isolation = 'database', but migration_engine connects to {connected!r} and "
                f"isolated_migration_db_url names {own!r}. The engine has to connect to the test's own database: "
                "build a custom migration_engine from the isolated_migration_db_url fixture, not from migration_db_url."
            )
        return True

    @pytest.fixture
    async def isolated_migration_schema(
        self,
        migration_db_url: str,
        _has_own_database: bool,
    ) -> AsyncGenerator[str, None]:
        """Create a unique PostgreSQL schema for this test run and drop it afterwards.

        With ``migration_isolation = "database"`` it is ``public`` of the test's own database.
        """
        if _has_own_database:
            yield "public"
            return
        async for schema in create_isolated_migration_schema(migration_db_url):
            yield schema
