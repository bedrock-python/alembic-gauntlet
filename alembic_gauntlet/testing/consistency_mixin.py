"""Migration correctness tests mixin."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

import pytest
from alembic.operations.ops import MigrateOperation
from alembic.script import ScriptDirectory
from sqlalchemy import text

from alembic_gauntlet.utils.diff import (
    DEFAULT_IGNORE_TABLES,
    _compare_through_env,
    _compare_to_metadata,
    compare_check_constraints,
    compare_enums,
    is_ignored_diff_item,
)
from alembic_gauntlet.utils.engine import _run_on_connection
from alembic_gauntlet.utils.migrations import (
    _downgrade_target,
    _format_search_path,
    _get_current_heads,
    _read_version_table,
    _revisions_from,
    _TransactionMode,
    get_all_revisions,
    run_alembic_downgrade,
    run_alembic_upgrade,
)
from alembic_gauntlet.utils.validation import validate_schema_name

if TYPE_CHECKING:
    from alembic.config import Config
    from sqlalchemy import MetaData
    from sqlalchemy.engine import Connection, Engine
    from sqlalchemy.ext.asyncio import AsyncEngine

# Type alias for the list returned by compare_metadata().
MigrationDiff = list[tuple[MigrateOperation, ...]]


class MigrationConsistencyMixin:
    """Core migration correctness tests.

    Optional class attributes:
        - ``migration_diff_compare_server_default: bool`` — pass ``compare_server_default``
          to Alembic in ``test_migrations_up_to_date``. Off by default, because a default
          present on one side only — a Python-side ``default=`` in the model, a
          ``server_default`` in the migration — is reported as drift.
        - ``migration_transaction_mode: "outer" | "alembic"``: passed to the runners as
          ``transaction_mode``. ``"outer"`` (the default) runs each upgrade and downgrade
          inside one transaction; ``"alembic"`` lets Alembic own the transactions, which
          ``autocommit_block()`` needs.
        - ``migration_search_path_extra: tuple[str, ...]``: schemas put on the ``search_path``
          after the isolated schema, passed to the runners as ``search_path_extra`` and used by
          the drift check. Empty by default, so a table missing from the isolated schema cannot
          resolve to a copy elsewhere; ``("public",)`` makes extensions installed in ``public``
          visible.
        - ``migration_diff_use_env_options: bool``: make ``test_migrations_up_to_date`` compare
          with the options ``env.py`` passes to ``context.configure()``, such as
          ``compare_type``, ``include_object``, ``include_name`` and ``include_schemas``. Off by
          default, when Alembic's defaults apply.
        - ``migration_stairway_from: str | None``: the oldest revision whose downgrade is
          tested. The stairway applies its ancestors without downgrading them, and
          ``test_downgrade_all_the_way`` stops once it is unapplied. ``None`` (the default)
          tests every revision. For histories whose old downgrades are known to be broken.
    """

    migration_diff_compare_server_default: ClassVar[bool] = False
    migration_diff_use_env_options: ClassVar[bool] = False
    migration_transaction_mode: ClassVar[_TransactionMode] = "outer"
    migration_search_path_extra: ClassVar[tuple[str, ...]] = ()
    migration_stairway_from: ClassVar[str | None] = None

    async def test_stairway_upgrade_downgrade(
        self,
        alembic_config: Config,
        migration_engine: AsyncEngine | Engine,
        isolated_migration_schema: str,
    ) -> None:
        """Verify every migration can be applied and rolled back individually (stairway test).

        For each revision in chronological order, the head included:
        1. Upgrade to this revision and assert it is a current head.
        2. Downgrade this revision alone, along its own parents: a merge goes back to all
           of its parents, a revision beside an applied sibling branch leaves that branch.
        3. Assert the revision is no longer a current head.
        4. Upgrade back and assert the heads are what they were before the downgrade. A
           downgrade that leaves behind a table or column its upgrade creates fails here,
           on the second ``upgrade()``.

        With ``migration_stairway_from`` set, the ancestors of that revision are only upgraded.
        """
        revisions = get_all_revisions(alembic_config)
        if not revisions:
            pytest.skip("No migrations found.")
        script = ScriptDirectory.from_config(alembic_config)
        mode = self.migration_transaction_mode
        version_table = await _read_version_table(
            migration_engine,
            alembic_config,
            isolated_migration_schema,
            transaction_mode=mode,
            search_path_extra=self.migration_search_path_extra,
        )

        for revision in _revisions_from(script, revisions, self.migration_stairway_from):
            await run_alembic_upgrade(
                migration_engine,
                alembic_config,
                target_schema=isolated_migration_schema,
                revision=revision,
                transaction_mode=mode,
                search_path_extra=self.migration_search_path_extra,
            )
            heads = await _get_current_heads(migration_engine, isolated_migration_schema, version_table)
            assert revision in heads, f"After upgrade to {revision!r}, got heads {sorted(heads)!r}."

            target = _downgrade_target(script, revision)
            await run_alembic_downgrade(
                migration_engine,
                alembic_config,
                target_schema=isolated_migration_schema,
                revision=target,
                transaction_mode=mode,
                search_path_extra=self.migration_search_path_extra,
            )
            heads_after = await _get_current_heads(migration_engine, isolated_migration_schema, version_table)
            assert revision not in heads_after, (
                f"After downgrade from {revision!r} to {target!r}, it is still a head: {sorted(heads_after)!r}."
            )

            await run_alembic_upgrade(
                migration_engine,
                alembic_config,
                target_schema=isolated_migration_schema,
                revision=revision,
                transaction_mode=mode,
                search_path_extra=self.migration_search_path_extra,
            )
            heads_again = await _get_current_heads(migration_engine, isolated_migration_schema, version_table)
            assert heads_again == heads, (
                f"After upgrading back to {revision!r}, expected heads {sorted(heads)!r}, got {sorted(heads_again)!r}."
            )

    async def test_migrations_up_to_date(
        self,
        alembic_config: Config,
        migration_engine: AsyncEngine | Engine,
        isolated_migration_schema: str,
        orm_metadata: MetaData,
    ) -> None:
        """Verify the database schema after a full upgrade matches the SQLAlchemy ORM metadata."""
        await run_alembic_upgrade(
            migration_engine,
            alembic_config,
            target_schema=isolated_migration_schema,
            transaction_mode=self.migration_transaction_mode,
            search_path_extra=self.migration_search_path_extra,
        )

        ignore_tables = DEFAULT_IGNORE_TABLES | frozenset(getattr(self, "migration_diff_ignore_tables", ()))

        def _run_check(sync_conn: Connection) -> MigrationDiff:
            validate_schema_name(isolated_migration_schema, sync_conn)
            search_path = _format_search_path(isolated_migration_schema, self.migration_search_path_extra)
            sync_conn.execute(text("SELECT set_config('search_path', :s, true)"), {"s": search_path})
            opts = {
                "version_table_schema": isolated_migration_schema,
                "compare_server_default": self.migration_diff_compare_server_default,
            }
            return _compare_to_metadata(sync_conn, orm_metadata, isolated_migration_schema, opts)

        if self.migration_diff_use_env_options:
            found = await _compare_through_env(
                migration_engine,
                alembic_config,
                orm_metadata,
                isolated_migration_schema,
                transaction_mode=self.migration_transaction_mode,
                search_path_extra=self.migration_search_path_extra,
                compare_server_default=self.migration_diff_compare_server_default,
            )
        else:
            found = await _run_on_connection(migration_engine, _run_check)
            version_table = await _read_version_table(
                migration_engine,
                alembic_config,
                isolated_migration_schema,
                transaction_mode=self.migration_transaction_mode,
                search_path_extra=self.migration_search_path_extra,
            )
            ignore_tables |= {version_table}
        diff = [d for d in found if not is_ignored_diff_item(d, ignore_tables)]

        assert not diff, (
            f"Database schema is out of sync with ORM models. Differences:\n{diff}\n"
            "Run: alembic revision --autogenerate"
        )

    async def test_check_constraints_match(
        self,
        alembic_config: Config,
        migration_engine: AsyncEngine | Engine,
        isolated_migration_schema: str,
        orm_metadata: MetaData,
    ) -> None:
        """Verify the CHECK constraints after a full upgrade match the SQLAlchemy ORM metadata, by name.

        ``compare_metadata()`` never compares CHECK constraints, so a constraint a
        migration forgot is invisible to ``test_migrations_up_to_date``.
        """
        await run_alembic_upgrade(
            migration_engine,
            alembic_config,
            target_schema=isolated_migration_schema,
            transaction_mode=self.migration_transaction_mode,
            search_path_extra=self.migration_search_path_extra,
        )

        ignore_tables = frozenset(getattr(self, "migration_diff_ignore_tables", ()))
        differences = await _run_on_connection(
            migration_engine,
            lambda conn: compare_check_constraints(conn, orm_metadata, isolated_migration_schema, ignore_tables),
        )

        assert not differences, "CHECK constraints are out of sync with ORM models:\n" + "\n".join(differences)

    async def test_enum_values_match(
        self,
        alembic_config: Config,
        migration_engine: AsyncEngine | Engine,
        isolated_migration_schema: str,
        orm_metadata: MetaData,
    ) -> None:
        """Verify every native ``Enum`` column's values after a full upgrade match the type in the database, in order.

        ``compare_metadata()`` never compares enum members, so a value a migration
        forgot to add is invisible to ``test_migrations_up_to_date``.
        """
        await run_alembic_upgrade(
            migration_engine,
            alembic_config,
            target_schema=isolated_migration_schema,
            transaction_mode=self.migration_transaction_mode,
            search_path_extra=self.migration_search_path_extra,
        )

        ignore_tables = frozenset(getattr(self, "migration_diff_ignore_tables", ()))
        differences = await _run_on_connection(
            migration_engine, lambda conn: compare_enums(conn, orm_metadata, isolated_migration_schema, ignore_tables)
        )

        assert not differences, "Enum values are out of sync with ORM models:\n" + "\n".join(differences)

    async def test_single_head_revision(self, alembic_config: Config) -> None:
        """Verify there is exactly one head revision (no unmerged branches)."""
        script = ScriptDirectory.from_config(alembic_config)
        heads = script.get_revisions("heads")
        assert len(heads) == 1, (
            f"Found {len(heads)} head revisions; expected exactly 1. Merge branches with: alembic merge"
        )

    async def test_downgrade_all_the_way(
        self,
        alembic_config: Config,
        migration_engine: AsyncEngine | Engine,
        isolated_migration_schema: str,
    ) -> None:
        """Verify all migrations can be downgraded to base one by one.

        With ``migration_stairway_from`` set, that revision is the last one downgraded and its
        ancestors stay applied.
        """
        mode = self.migration_transaction_mode
        await run_alembic_upgrade(
            migration_engine,
            alembic_config,
            target_schema=isolated_migration_schema,
            revision="head",
            transaction_mode=mode,
            search_path_extra=self.migration_search_path_extra,
        )

        revisions = get_all_revisions(alembic_config)
        if not revisions:
            pytest.skip("No migrations found.")
        script = ScriptDirectory.from_config(alembic_config)
        downgraded = _revisions_from(script, revisions, self.migration_stairway_from)
        version_table = await _read_version_table(
            migration_engine,
            alembic_config,
            isolated_migration_schema,
            transaction_mode=mode,
            search_path_extra=self.migration_search_path_extra,
        )

        for revision in reversed(downgraded):
            heads = await _get_current_heads(migration_engine, isolated_migration_schema, version_table)
            assert revision in heads, f"Expected {revision!r} among the current heads, got {sorted(heads)!r}."

            await run_alembic_downgrade(
                migration_engine,
                alembic_config,
                target_schema=isolated_migration_schema,
                revision=_downgrade_target(script, revision),
                transaction_mode=mode,
                search_path_extra=self.migration_search_path_extra,
            )

        final = await _get_current_heads(migration_engine, isolated_migration_schema, version_table)
        unexpected = final - (set(revisions) - set(downgraded))
        assert not unexpected, f"After full downgrade expected base, got heads {sorted(unexpected)!r}."
