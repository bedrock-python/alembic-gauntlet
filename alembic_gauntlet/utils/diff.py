"""Schema diff helpers for migration consistency tests."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from alembic.autogenerate import compare_metadata
from alembic.runtime.environment import EnvironmentContext
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from alembic.util.sqla_compat import _get_constraint_final_name
from sqlalchemy import CheckConstraint, Enum, inspect
from sqlalchemy.dialects.postgresql.base import PGInspector

from alembic_gauntlet.utils.migrations import _SCHEMA_PREFIX, _run_command, _TransactionMode

if TYPE_CHECKING:
    from alembic.config import Config
    from sqlalchemy import MetaData
    from sqlalchemy.engine import Connection, Engine
    from sqlalchemy.ext.asyncio import AsyncEngine

DEFAULT_IGNORE_TABLES: frozenset[str] = frozenset({"alembic_version"})


def is_ignored_diff_item(diff_item: tuple, ignore_tables: frozenset[str]) -> bool:
    """Return ``True`` if this diff item should be excluded from schema diff checks.

    Filters out tables and their indexes that exist in the database but are absent
    from ORM metadata — for example, partition tables auto-created by PostgreSQL.

    Args:
        diff_item: A single item from Alembic's ``compare_metadata()`` result.
        ignore_tables: Set of table names to skip.
    """
    if len(diff_item) < 2:
        return False
    op, first = diff_item[0], diff_item[1]
    if op == "remove_table":
        name = getattr(first, "name", None)
        return name in ignore_tables if name else False
    if op == "remove_index":
        table = getattr(first, "table", None)
        name = getattr(table, "name", None) if table is not None else None
        return name in ignore_tables if name else False
    return False


def _compare_to_metadata(
    sync_conn: Connection, metadata: MetaData, schema: str, opts: Mapping[str, Any]
) -> list[tuple[Any, ...]]:
    # Reflection lists every table visible on the search_path; compare the isolated schema's only.
    own_tables = set(inspect(sync_conn).get_table_names(schema=schema))
    include_name = opts.get("include_name")

    def _include_name(name: str | None, type_: str, parent_names: Any) -> bool:
        if type_ == "table" and parent_names.get("schema_name") is None and name not in own_tables:
            return False
        # With include_schemas the isolated schema is listed twice, as the default schema and by
        # name, next to the schemas of tests running in parallel.
        if type_ == "schema" and name is not None and (name == schema or name.startswith(_SCHEMA_PREFIX)):
            return False
        return include_name is None or include_name(name, type_, parent_names)

    context = MigrationContext.configure(sync_conn, opts={**opts, "include_name": _include_name})
    diff = compare_metadata(context, metadata)
    assert isinstance(diff, list)
    return diff


async def _compare_through_env(
    engine: AsyncEngine | Engine,
    alembic_config: Config,
    metadata: MetaData,
    schema: str,
    *,
    transaction_mode: _TransactionMode,
    search_path_extra: Sequence[str],
    compare_server_default: bool,
) -> list[tuple[Any, ...]]:
    # Runs env.py the way "alembic check" does, with a function in place of the migrations, and
    # compares with the options env.py passed to context.configure().
    diffs: list[list[tuple[Any, ...]]] = []

    def _compare(_heads: Any, context: MigrationContext) -> list[Any]:
        assert context.connection is not None
        opts = {
            **context.opts,
            "compare_server_default": context.opts.get("compare_server_default") or compare_server_default,
            # Alembic leaves its version table out when it is in the schema being compared, and
            # the isolated schema is compared as the default one.
            "version_table_schema": None,
        }
        diffs.append(_compare_to_metadata(context.connection, metadata, schema, opts))
        return []

    def _run_env(config: Config, _revision: str) -> None:
        script = ScriptDirectory.from_config(config)
        with EnvironmentContext(config, script, fn=_compare):
            script.run_env()

    await _run_command(_run_env, engine, alembic_config, schema, "head", transaction_mode, search_path_extra)
    if not diffs:
        raise RuntimeError("env.py did not call context.run_migrations(), so nothing was compared.")
    return [item for diff in diffs for item in diff]


def compare_check_constraints(
    sync_conn: Connection,
    metadata: MetaData,
    schema: str,
    ignore_tables: frozenset[str] = frozenset(),
) -> list[str]:
    """Compare the CHECK constraints ``metadata`` declares with the ones in ``schema``, by name.

    Alembic's ``compare_metadata()`` never looks at CHECK constraints. Names are resolved
    the way the DDL would render them — the metadata's naming convention applied, a
    deferred name such as ``Boolean(create_constraint=True)`` filled in, anything over 63
    characters truncated — through the same Alembic helper autogenerate uses for index
    and unique constraint names.

    A named constraint the models declare and the database lacks is always reported.
    One the database has and the models do not is reported unless the table also
    declares an unnamed check constraint, which carries whatever name PostgreSQL gave
    it. Unnamed constraints are never compared.

    A table with a ``schema`` of its own is looked up there when ``schema`` does not have it.

    Args:
        sync_conn: Synchronous SQLAlchemy connection.
        metadata: SQLAlchemy ``MetaData`` of the ORM models.
        schema: PostgreSQL schema the migrations ran in.
        ignore_tables: Table names to skip.

    Returns:
        One line per difference; empty when the constraints match.
    """
    inspector = inspect(sync_conn)
    isolated_tables = set(inspector.get_table_names(schema=schema))
    name_counts = Counter(table.name for table in metadata.sorted_tables)
    differences: list[str] = []
    for table in metadata.sorted_tables:
        if table.name in ignore_tables:
            continue
        table_schema, label = schema, table.name
        # MetaData(schema=...) over migrations that name no schema puts the table in the isolated
        # one. Two models of one name are different tables, each in the schema it names.
        if table.schema is not None and (table.name not in isolated_tables or name_counts[table.name] > 1):
            table_schema, label = table.schema, table.fullname
        names = {
            _get_constraint_final_name(constraint, sync_conn.dialect)
            for constraint in table.constraints
            if isinstance(constraint, CheckConstraint)
        }
        expected = {name for name in names if name}
        constraints = inspector.get_check_constraints(table.name, schema=table_schema)
        actual = {name for c in constraints if (name := c["name"])}
        for name in sorted(expected - actual):
            differences.append(
                f"Check constraint '{name}' on table '{label}' is in the models but not in the database."
            )
        if None not in names:
            for name in sorted(actual - expected):
                differences.append(
                    f"Check constraint '{name}' on table '{label}' is in the database but not in the models."
                )
    return differences


def compare_enums(
    sync_conn: Connection,
    metadata: MetaData,
    schema: str,
    ignore_tables: frozenset[str] = frozenset(),
) -> list[str]:
    """Compare the values of every native ``Enum`` column in ``metadata`` with its type in the database.

    Alembic's ``compare_metadata()`` never looks at enum members. Values are compared as
    ordered lists, so a value added in the wrong position counts as a difference. The type
    is looked up in ``Enum.schema`` when set, otherwise in ``schema``. Non-native and
    unnamed enums have no type in the database and are skipped; a type in the database
    that no column uses is not reported.

    Args:
        sync_conn: Synchronous SQLAlchemy connection.
        metadata: SQLAlchemy ``MetaData`` of the ORM models.
        schema: PostgreSQL schema the migrations ran in.
        ignore_tables: Table names to skip.

    Returns:
        One line per difference; empty when the enums match.
    """
    inspector = inspect(sync_conn)
    assert isinstance(inspector, PGInspector)
    expected: dict[tuple[str, str], list[str]] = {}
    for table in metadata.sorted_tables:
        if table.name in ignore_tables:
            continue
        for column in table.columns:
            enum = column.type
            if isinstance(enum, Enum) and enum.native_enum and enum.name:
                expected[(enum.schema or schema, enum.name)] = list(enum.enums)
    actual = {(e["schema"], e["name"]): e["labels"] for e in inspector.get_enums(schema="*")}

    differences: list[str] = []
    for (type_schema, name), values in sorted(expected.items()):
        labels = actual.get((type_schema, name))
        if labels is None:
            differences.append(
                f"Enum type '{name}' in schema '{type_schema}' is in the models but not in the database."
            )
        elif labels != values:
            differences.append(f"Enum type '{name}' has values {labels} in the database and {values} in the models.")
    return differences
