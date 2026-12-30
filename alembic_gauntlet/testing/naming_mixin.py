"""Naming convention tests mixin."""

from __future__ import annotations

from typing import TYPE_CHECKING, ClassVar

from alembic_gauntlet.utils.convention import rules_from_metadata
from alembic_gauntlet.utils.engine import _run_on_connection
from alembic_gauntlet.utils.migrations import _read_version_table, _TransactionMode, run_alembic_upgrade
from alembic_gauntlet.utils.naming import fetch_table_naming_results, validate_naming_results

if TYPE_CHECKING:
    from alembic.config import Config
    from sqlalchemy import MetaData
    from sqlalchemy.engine import Engine
    from sqlalchemy.ext.asyncio import AsyncEngine

_UNSET: object = object()


class MigrationNamingMixin:
    """Naming convention tests for database objects.

    Naming rules are resolved in three layers (last wins):

    1. Built-in defaults (e.g. ``allowed_fk_suffixes = ["_fkey"]``).
    2. Rules derived from ``orm_metadata.naming_convention`` (if present). A template
       with a literal prefix or suffix sets both lists of its category, so
       ``"pk": "pk_%(table_name)s"`` leaves ``allowed_pk_suffixes`` empty.
    3. Attributes explicitly set on the subclass, one list at a time.

    Layer 3 wins only when the attribute is explicitly overridden on the class,
    not inherited from ``MigrationNamingMixin`` itself.

    ``migration_transaction_mode`` and ``migration_search_path_extra`` are passed to the upgrade as in
    ``MigrationConsistencyMixin``.
    """

    migration_transaction_mode: ClassVar[_TransactionMode] = "outer"
    migration_search_path_extra: ClassVar[tuple[str, ...]] = ()

    allowed_index_prefixes: ClassVar[object] = _UNSET
    allowed_index_suffixes: ClassVar[object] = _UNSET
    allowed_fk_prefixes: ClassVar[object] = _UNSET
    allowed_fk_suffixes: ClassVar[object] = _UNSET
    allowed_check_prefixes: ClassVar[object] = _UNSET
    allowed_check_suffixes: ClassVar[object] = _UNSET
    allowed_uq_prefixes: ClassVar[object] = _UNSET
    allowed_uq_suffixes: ClassVar[object] = _UNSET
    allowed_pk_prefixes: ClassVar[object] = _UNSET
    allowed_pk_suffixes: ClassVar[object] = _UNSET

    _DEFAULTS: ClassVar[dict[str, list[str]]] = {
        "allowed_index_prefixes": ["idx_", "uq_"],
        "allowed_index_suffixes": ["_idx", "_pkey", "_key"],
        "allowed_fk_prefixes": ["fk_"],
        "allowed_fk_suffixes": ["_fkey"],
        "allowed_check_prefixes": ["chk_"],
        "allowed_check_suffixes": [],
        "allowed_uq_prefixes": ["uq_"],
        "allowed_uq_suffixes": [],
        "allowed_pk_prefixes": ["pk_"],
        "allowed_pk_suffixes": ["_pkey"],
    }

    def _resolve_naming_rules(self, metadata: MetaData) -> dict[str, list[str]]:
        """Merge defaults → metadata convention → explicit class overrides."""
        # Layer 1: defaults
        resolved = dict(self._DEFAULTS)

        # Layer 2: rules derived from naming_convention, per category. A template with a
        # literal on one side only must not keep the other side's default: for fk and pk
        # those defaults are the names PostgreSQL gives unnamed constraints.
        meta_rules = rules_from_metadata(metadata)
        categories = [
            ("index", meta_rules.index_prefixes, meta_rules.index_suffixes),
            ("fk", meta_rules.fk_prefixes, meta_rules.fk_suffixes),
            ("check", meta_rules.check_prefixes, meta_rules.check_suffixes),
            ("uq", meta_rules.uq_prefixes, meta_rules.uq_suffixes),
            ("pk", meta_rules.pk_prefixes, meta_rules.pk_suffixes),
        ]
        for category, prefixes, suffixes in categories:
            if prefixes or suffixes:
                resolved[f"allowed_{category}_prefixes"] = list(prefixes)
                resolved[f"allowed_{category}_suffixes"] = list(suffixes)

        # Special handling: PostgreSQL implements UniqueConstraint as indexes,
        # so when 'uq' convention is defined, add uq prefixes/suffixes to allowed_index_* as well
        if meta_rules.uq_prefixes:
            resolved["allowed_index_prefixes"] = list(
                set(resolved["allowed_index_prefixes"]) | set(meta_rules.uq_prefixes)
            )
        if meta_rules.uq_suffixes:
            resolved["allowed_index_suffixes"] = list(
                set(resolved["allowed_index_suffixes"]) | set(meta_rules.uq_suffixes)
            )

        # Layer 3: explicit class-level overrides (not inherited _UNSET sentinel).
        # Walk the MRO up to (but not including) MigrationNamingMixin itself so
        # that intermediate base classes (e.g. MigrationTestBase subclasses) are
        # also considered, while the sentinel values defined here are ignored.
        for attr in self._DEFAULTS:
            for cls in type(self).__mro__:
                if cls is MigrationNamingMixin:
                    break
                if attr in cls.__dict__:
                    resolved[attr] = cls.__dict__[attr]
                    break

        return resolved

    async def test_naming_conventions(
        self,
        alembic_config: Config,
        migration_engine: AsyncEngine | Engine,
        isolated_migration_schema: str,
        orm_metadata: MetaData,
    ) -> None:
        """Verify indexes and constraints follow naming conventions after a full upgrade.

        Naming rules are auto-derived from ``orm_metadata.naming_convention`` when present,
        falling back to built-in defaults. Explicit class attributes always take priority.
        """
        await run_alembic_upgrade(
            migration_engine,
            alembic_config,
            target_schema=isolated_migration_schema,
            transaction_mode=self.migration_transaction_mode,
            search_path_extra=self.migration_search_path_extra,
        )

        results = await _run_on_connection(
            migration_engine, lambda conn: fetch_table_naming_results(conn, schema=isolated_migration_schema)
        )

        version_table = await _read_version_table(
            migration_engine,
            alembic_config,
            isolated_migration_schema,
            transaction_mode=self.migration_transaction_mode,
            search_path_extra=self.migration_search_path_extra,
        )
        ignore_tables = {version_table, *getattr(self, "migration_diff_ignore_tables", ())}
        filtered = {t: r for t, r in results.items() if t not in ignore_tables}

        rules = self._resolve_naming_rules(orm_metadata)
        validate_naming_results(filtered, **rules)
