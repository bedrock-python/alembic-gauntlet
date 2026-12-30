"""Migration runner and schema isolation utilities."""

from __future__ import annotations

import uuid
from collections.abc import AsyncGenerator, Callable, Sequence
from typing import Any, Literal, get_args

from alembic import command
from alembic.config import Config
from alembic.runtime.environment import EnvironmentContext
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine, make_url
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.schema import CreateSchema, DropSchema

from alembic_gauntlet.utils.engine import _open_engine, _run_on_connection
from alembic_gauntlet.utils.validation import validate_schema_name

_TransactionMode = Literal["outer", "alembic"]
_SCHEMA_PREFIX = "test_mig_"
_DEFAULT_VERSION_TABLE = "alembic_version"


async def run_alembic_upgrade(
    engine: AsyncEngine | Engine,
    alembic_config: Config,
    target_schema: str = "public",
    revision: str = "head",
    *,
    transaction_mode: _TransactionMode = "outer",
    search_path_extra: Sequence[str] = (),
) -> None:
    """Run ``alembic upgrade`` programmatically without spawning a subprocess.

    Args:
        engine: SQLAlchemy engine, async or sync.
        alembic_config: Alembic config object (typically from ``alembic.ini``).
        target_schema: PostgreSQL schema to run migrations in. Defaults to ``"public"``.
        revision: Target revision identifier. Defaults to ``"head"``.
        transaction_mode: ``"outer"`` runs the migrations inside one transaction the runner
            opens. ``"alembic"`` hands ``env.py`` a connection outside any transaction, so
            Alembic begins and commits its own and ``autocommit_block()`` works.
        search_path_extra: Schemas to put on the ``search_path`` after ``target_schema``, such as
            ``("public",)`` when an extension's types or operator classes live there. In
            ``"alembic"`` mode the runner sets the path; in ``"outer"`` mode ``env.py`` reads
            them from ``alembic_config.attributes["search_path_extra"]``.
    """
    await _run_command(
        command.upgrade, engine, alembic_config, target_schema, revision, transaction_mode, search_path_extra
    )


async def run_alembic_downgrade(
    engine: AsyncEngine | Engine,
    alembic_config: Config,
    target_schema: str = "public",
    revision: str = "base",
    *,
    transaction_mode: _TransactionMode = "outer",
    search_path_extra: Sequence[str] = (),
) -> None:
    """Run ``alembic downgrade`` programmatically without spawning a subprocess.

    Args:
        engine: SQLAlchemy engine, async or sync.
        alembic_config: Alembic config object.
        target_schema: PostgreSQL schema to run migrations in. Defaults to ``"public"``.
        revision: Target revision identifier. Defaults to ``"base"``.
        transaction_mode: ``"outer"`` or ``"alembic"``; see :func:`run_alembic_upgrade`.
        search_path_extra: Schemas to put on the ``search_path`` after ``target_schema``; see
            :func:`run_alembic_upgrade`.
    """
    await _run_command(
        command.downgrade, engine, alembic_config, target_schema, revision, transaction_mode, search_path_extra
    )


async def _run_command(
    alembic_command: Callable[[Config, str], None],
    engine: AsyncEngine | Engine,
    alembic_config: Config,
    target_schema: str,
    revision: str,
    transaction_mode: _TransactionMode,
    search_path_extra: Sequence[str],
) -> None:
    if transaction_mode not in get_args(_TransactionMode):
        raise ValueError(f"transaction_mode must be 'outer' or 'alembic', got {transaction_mode!r}.")
    extra = _search_path_extra(search_path_extra)

    def _run(sync_conn: Connection) -> None:
        validate_schema_name(target_schema, sync_conn)
        for schema in extra:
            validate_schema_name(schema, sync_conn)
        if transaction_mode == "alembic":
            # Session level, so the path outlives the commits Alembic makes. The commit
            # ends the transaction the queries above began.
            search_path = _format_search_path(target_schema, extra)
            sync_conn.execute(text("SELECT set_config('search_path', :s, false)"), {"s": search_path})
            sync_conn.commit()
        alembic_config.attributes["target_schema"] = target_schema
        alembic_config.attributes["search_path_extra"] = extra
        alembic_config.attributes["connection"] = sync_conn
        try:
            alembic_command(alembic_config, revision)
        finally:
            alembic_config.attributes.pop("connection", None)
            alembic_config.attributes.pop("search_path_extra", None)
            alembic_config.attributes.pop("target_schema", None)
        if transaction_mode == "alembic":
            # Commit what Alembic left open: the read-only queries of a run with nothing to
            # do, or the whole run when env.py began the transaction before configure().
            sync_conn.commit()

    def _run_and_invalidate(sync_conn: Connection) -> None:
        try:
            _run(sync_conn)
        finally:
            # The session-level search_path must not reach a pool with this connection.
            sync_conn.invalidate()

    if transaction_mode == "outer":
        await _run_on_connection(engine, _run, begin=True)
    else:
        await _run_on_connection(engine, _run_and_invalidate)


async def _run_through_env(
    fn: Callable[[MigrationContext], None],
    engine: AsyncEngine | Engine,
    alembic_config: Config,
    target_schema: str,
    *,
    transaction_mode: _TransactionMode,
    search_path_extra: Sequence[str],
) -> None:
    # Runs env.py the way "alembic check" does, with fn in place of the migrations.
    def _call(_heads: Any, context: MigrationContext) -> list[Any]:
        fn(context)
        return []

    def _run_env(config: Config, revision: str) -> None:
        script = ScriptDirectory.from_config(config)
        with EnvironmentContext(config, script, fn=_call, destination_rev=revision, dont_mutate=True):
            script.run_env()

    await _run_command(_run_env, engine, alembic_config, target_schema, "head", transaction_mode, search_path_extra)


async def _read_version_table(
    engine: AsyncEngine | Engine,
    alembic_config: Config,
    target_schema: str,
    *,
    transaction_mode: _TransactionMode,
    search_path_extra: Sequence[str],
) -> str:
    # The version_table env.py passes to context.configure().
    names: list[str] = []
    await _run_through_env(
        lambda context: names.append(context.version_table),
        engine,
        alembic_config,
        target_schema,
        transaction_mode=transaction_mode,
        search_path_extra=search_path_extra,
    )
    return names[0] if names else _DEFAULT_VERSION_TABLE


def _search_path_extra(search_path_extra: Sequence[str]) -> tuple[str, ...]:
    if isinstance(search_path_extra, str):
        raise TypeError(f"search_path_extra must be a sequence of schema names, got the string {search_path_extra!r}.")
    return tuple(search_path_extra)


def _format_search_path(target_schema: str, search_path_extra: Sequence[str]) -> str:
    return ", ".join('"' + schema.replace('"', '""') + '"' for schema in (target_schema, *search_path_extra))


async def get_current_revision(
    engine: AsyncEngine | Engine,
    target_schema: str = "public",
    *,
    version_table: str = _DEFAULT_VERSION_TABLE,
) -> str | None:
    """Return the current Alembic revision for the given schema, or ``None`` if at base.

    Args:
        engine: SQLAlchemy engine, async or sync.
        target_schema: PostgreSQL schema to inspect. Defaults to ``"public"``.
        version_table: Name of Alembic's version table, when ``env.py`` passes its own
            ``version_table`` to ``context.configure()``. Defaults to ``"alembic_version"``.
    """

    def _get_rev(sync_conn: Connection) -> str | None:
        validate_schema_name(target_schema, sync_conn)
        ctx = MigrationContext.configure(
            sync_conn,
            opts={"version_table": version_table, "version_table_schema": target_schema},
        )
        return ctx.get_current_revision()  # type: ignore[no-any-return]

    return await _run_on_connection(engine, _get_rev)


async def _get_current_heads(engine: AsyncEngine | Engine, target_schema: str, version_table: str) -> set[str]:
    def _get_heads(sync_conn: Connection) -> set[str]:
        validate_schema_name(target_schema, sync_conn)
        ctx = MigrationContext.configure(
            sync_conn, opts={"version_table": version_table, "version_table_schema": target_schema}
        )
        return set(ctx.get_current_heads())

    return await _run_on_connection(engine, _get_heads)


def _downgrade_target(script: ScriptDirectory, revision: str) -> str:
    # The target that unapplies this revision alone. The parent's id would also unapply every
    # other applied descendant of the parent, a sibling branch among them. "<rev>@-1" steps
    # back along the revision's own branch; for a merge it is ambiguous, and "<rev>@<parent>"
    # unapplies the merge alone, leaving all of its parents applied. Alembic before 1.12.1
    # keeps a merge's down_revision as the list the script wrote.
    down_revision = script.get_revision(revision).down_revision
    if isinstance(down_revision, (tuple, list)):
        return f"{revision}@{down_revision[0]}"
    return f"{revision}@-1"


def _revisions_from(script: ScriptDirectory, revisions: list[str], start: str | None) -> list[str]:
    # Everything but the ancestors of start, its depends_on revisions included. A revision on a
    # sibling branch is not an ancestor and stays, so nothing beyond the older history is skipped.
    if start is None:
        return revisions
    first = script.get_revision(start)
    if first is None:
        raise ValueError(f"migration_stairway_from must name a revision, got {start!r}.")
    ancestors = {rev.revision for rev in script.iterate_revisions(first.revision, "base")} - {first.revision}
    return [revision for revision in revisions if revision not in ancestors]


def get_all_revisions(alembic_config: Config) -> list[str]:
    """Return all migration revision IDs in chronological order (base → head).

    Args:
        alembic_config: Alembic config object.
    """
    script = ScriptDirectory.from_config(alembic_config)
    # walk_revisions() yields head → base; reverse for base → head order.
    return list(reversed([rev.revision for rev in script.walk_revisions() if rev.revision]))


async def create_isolated_migration_schema(
    migration_db_url: str,
) -> AsyncGenerator[str, None]:
    """Create a unique PostgreSQL schema for one test run, yield it, then drop it.

    Uses a dedicated engine so that schema creation and deletion do not interfere
    with the connection pool used by the migration engine.

    Schema name format: ``test_mig_{8-char hex}``.

    Args:
        migration_db_url: DSN of the test database, with an async or a sync driver.

    Yields:
        The name of the freshly created schema.
    """
    schema = f"{_SCHEMA_PREFIX}{uuid.uuid4().hex[:8]}"
    validate_schema_name(schema)

    async with _open_engine(migration_db_url) as engine:
        try:
            await _run_on_connection(engine, lambda conn: conn.execute(CreateSchema(schema)), begin=True)
            yield schema
        finally:
            drop = DropSchema(schema, cascade=True, if_exists=True)
            await _run_on_connection(engine, lambda conn: conn.execute(drop), begin=True)


async def create_isolated_migration_database(
    migration_db_url: str,
) -> AsyncGenerator[str, None]:
    """Create an empty PostgreSQL database for one test run, yield its URL, then drop it.

    The database is created on the server ``migration_db_url`` points to, through a connection
    to that URL; the database named there is not touched. The role needs ``CREATEDB``, and
    dropping with connections still open needs PostgreSQL 13.

    Database name format: ``test_mig_{8-char hex}``.

    Args:
        migration_db_url: DSN of the test database, with an async or a sync driver.

    Yields:
        ``migration_db_url`` with the name of the freshly created database.
    """
    url = make_url(migration_db_url)
    database = f"test_mig_{uuid.uuid4().hex[:8]}"

    # CREATE DATABASE and DROP DATABASE cannot run inside a transaction.
    async with _open_engine(url, isolation_level="AUTOCOMMIT") as engine:
        await _run_on_connection(engine, lambda conn: conn.execute(text(f'CREATE DATABASE "{database}"')))
        try:
            yield url.set(database=database).render_as_string(hide_password=False)
        finally:
            drop = text(f'DROP DATABASE IF EXISTS "{database}" WITH (FORCE)')
            await _run_on_connection(engine, lambda conn: conn.execute(drop))
