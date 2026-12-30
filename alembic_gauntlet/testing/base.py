"""Base class combining all migration test mixins."""

from __future__ import annotations

from typing import ClassVar

from alembic_gauntlet.testing.consistency_mixin import MigrationConsistencyMixin
from alembic_gauntlet.testing.naming_mixin import MigrationNamingMixin
from alembic_gauntlet.testing.schema_mixin import MigrationSchemaMixin


class MigrationTestBase(
    MigrationSchemaMixin,
    MigrationConsistencyMixin,
    MigrationNamingMixin,
):
    """Base class for database migration tests.

    Inherit from this class and provide the following fixtures to get all seven
    migration tests for free:

    Required fixtures:
        - ``migration_db_url: str`` — DSN of the test database, with an async or a sync driver.
        - ``orm_metadata: MetaData`` — SQLAlchemy metadata of your ORM models.

    Auto-provided fixtures (override if needed):
        - ``alembic_config`` — reads ``alembic.ini`` from the current directory.
        - ``migration_engine`` — engine with NullPool: an ``AsyncEngine``, or an ``Engine`` for a sync driver.
        - ``isolated_migration_schema`` — unique schema per test, auto-dropped.
        - ``isolated_migration_db_url``: DSN ``migration_engine`` connects to, the test's own
          database when ``migration_isolation`` is ``"database"``.

    Optional class attributes:
        - ``migration_isolation: "schema" | "database"``: ``"schema"`` (the default) runs each
          test in a schema of its own. ``"database"`` runs it in ``public`` of a database of its
          own, for histories that name ``public`` themselves.
        - ``migration_diff_ignore_tables: list[str]`` — table names to exclude from
          the schema diff, check constraint, enum and naming checks (e.g. auto-generated
          partition tables).
        - ``migration_diff_compare_server_default: bool`` — also compare server defaults
          in the schema diff. Off by default; see ``MigrationConsistencyMixin``.
        - ``migration_diff_use_env_options: bool``: compare with the options ``env.py`` passes to
          ``context.configure()``, as ``alembic check`` does. Off by default.
        - ``migration_transaction_mode: "outer" | "alembic"``: ``"outer"`` (the default)
          runs every upgrade and downgrade inside one transaction the runner opens.
          ``"alembic"`` lets Alembic begin and commit its own, for migrations that use
          ``autocommit_block()`` or ``transaction_per_migration``; ``env.py`` must then
          run nothing on the injected connection before ``context.configure()``.
        - ``migration_search_path_extra: tuple[str, ...]``: schemas put on the ``search_path``
          after the isolated schema, such as ``("public",)`` for extensions installed there.
          Empty by default, so the isolated schema is the only one the migrations see.
        - ``migration_stairway_from: str | None``: the oldest revision whose downgrade the
          stairway and the full downgrade test. Its ancestors are only upgraded. ``None`` by
          default, which tests every revision.
        - ``allowed_index_prefixes``, ``allowed_index_suffixes``, ``allowed_fk_prefixes``,
          ``allowed_fk_suffixes``, ``allowed_check_prefixes``, ``allowed_check_suffixes``,
          ``allowed_uq_prefixes``, ``allowed_uq_suffixes``, ``allowed_pk_prefixes``,
          ``allowed_pk_suffixes`` — override naming convention rules. When not set,
          rules are auto-derived from ``orm_metadata.naming_convention`` (if present),
          falling back to built-in defaults.

    Example — zero config when ``MetaData`` carries a ``naming_convention``::

        DB_NAMING_CONVENTION = {
            "ix": "%(column_0_label)s_idx",
            "uq": "%(table_name)s_%(column_0_name)s_key",
            "ck": "%(table_name)s_%(constraint_name)s_check",
            "fk": "%(table_name)s_%(column_0_name)s_fkey",
            "pk": "%(table_name)s_pkey",
        }
        Base = declarative_base(metadata=MetaData(naming_convention=DB_NAMING_CONVENTION))

        class TestMyMigrations(MigrationTestBase):
            @pytest.fixture
            def orm_metadata(self) -> MetaData:
                return Base.metadata  # naming rules derived automatically

    Example — explicit override::

        class TestMyMigrations(MigrationTestBase):
            migration_diff_ignore_tables = ["events_partitioned_default"]
            allowed_fk_prefixes = ["fk_"]

            @pytest.fixture
            def orm_metadata(self) -> MetaData:
                return Base.metadata
    """

    migration_diff_ignore_tables: ClassVar[list[str]] = []
