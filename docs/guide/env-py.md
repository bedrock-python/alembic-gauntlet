# Configuring env.py

Alembic's `env.py` is the bridge between your application and the migration engine.
`alembic-gauntlet` injects a `connection` and a `target_schema` into
`alembic_config.attributes` before running each test — your `env.py` must read
those values so the library can drive migrations into isolated schemas.

## How alembic-gauntlet communicates with env.py

Before calling `alembic upgrade` / `alembic downgrade`, the library sets:

| Key | Type | Description |
|-----|------|-------------|
| `config.attributes["connection"]` | `sqlalchemy.engine.Connection` | Ready-to-use sync connection. If present, skip engine creation and use this directly. |
| `config.attributes["target_schema"]` | `str` | Schema to migrate into (e.g. `test_mig_a1b2c3d4`). Fall back to `MIGRATION_SCHEMA` env var or `"public"`. |
| `config.attributes["search_path_extra"]` | `tuple[str, ...]` | Schemas to put on the `search_path` after `target_schema`, from `migration_search_path_extra`. Empty by default; see [Extensions and other schemas](#extensions-and-other-schemas). |

All three are cleaned up automatically after each test run.

## Minimal env.py

```python
import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

config = context.config

# Support injected schema (alembic-gauntlet) or env var override
target_schema = config.attributes.get("target_schema") or os.getenv("MIGRATION_SCHEMA", "public")
# Alembic spells the default schema None; see "The version table in public" below
version_table_schema = None if target_schema == "public" else target_schema
# Schemas after target_schema on the search_path; see "Extensions and other schemas" below
search_path_extra = config.attributes.get("search_path_extra", ())

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Import your ORM metadata here
from myapp.db import Base
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        version_table_schema=version_table_schema,
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    if target_schema != "public":
        from sqlalchemy import text
        connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{target_schema}"'))
        # SET LOCAL — scoped to the current transaction only.
        # Never use plain SET here: it would persist on the connection after
        # it is returned to the pool and corrupt search_path for other callers.
        search_path = ", ".join(f'"{schema}"' for schema in (target_schema, *search_path_extra))
        connection.execute(text(f"SET LOCAL search_path TO {search_path}"))

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=version_table_schema,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    url = config.get_main_option("sqlalchemy.url")
    engine = create_async_engine(url, poolclass=NullPool)
    async with engine.connect() as conn:
        await conn.run_sync(do_run_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    # alembic-gauntlet injects a ready connection — use it directly
    if config.attributes.get("connection") is not None:
        do_run_migrations(config.attributes["connection"])
    else:
        asyncio.run(run_migrations_online())
```

### With a sync driver

The connection the tests inject is a sync `Connection` with every driver, so
`do_run_migrations` stays as it is. Only the part that `alembic upgrade` runs changes when the
project uses psycopg2:

```python
def run_migrations_online() -> None:
    from sqlalchemy import create_engine
    from sqlalchemy.pool import NullPool

    engine = create_engine(config.get_main_option("sqlalchemy.url"), poolclass=NullPool)
    with engine.connect() as conn:
        do_run_migrations(conn)
```

Call it as `run_migrations_online()` at the bottom of the file, without `asyncio.run`.

## The version table in public

Pass `None`, not `"public"`, when migrations run in the default schema. Autogenerate
leaves Alembic's own `alembic_version` table out of the comparison only when the schema it
reflects is the one named in `version_table_schema`, and it reflects the default schema as
`None`. With `version_table_schema="public"` the table no longer matches, and
`alembic revision --autogenerate` writes `op.drop_table('alembic_version')` into the new
revision:

```python
# WRONG: autogenerate against public proposes dropping alembic_version
context.configure(connection=connection, target_metadata=target_metadata,
                  version_table_schema="public")

# RIGHT: None for the default schema, the schema name for any other
context.configure(connection=connection, target_metadata=target_metadata,
                  version_table_schema=None if target_schema == "public" else target_schema)
```

The tests are not affected: alembic-gauntlet always injects a `test_mig_*` schema.

## A version table with another name

Pass `version_table="app_versions"` to `context.configure()` as usual. The tests read the name
from `env.py`, so there is nothing to set on the test class. In a test of your own, tell
`get_current_revision` about it:

```python
await get_current_revision(engine, target_schema=schema, version_table="app_versions")
```

## Critical: SET LOCAL, not SET

!!! danger "Never use plain `SET search_path` in migrations"
    ```python
    # ❌ WRONG — persists on the connection after it returns to the pool
    connection.execute(text(f'SET search_path TO "{target_schema}"'))

    # ✅ CORRECT — scoped to the current transaction only
    connection.execute(text(f'SET LOCAL search_path TO "{target_schema}"'))
    ```

    Plain `SET` changes the session-level `search_path`. When the connection is
    returned to a connection pooler (PgBouncer, pgpool, SQLAlchemy's own pool),
    it carries the altered `search_path` into the next caller's query — silently
    routing their queries to the wrong schema.

    `SET LOCAL` is automatically rolled back when the transaction ends, so the
    connection is always returned to the pool in a clean state.

## Handling non-public schemas

The `do_run_migrations` function above creates the schema if it doesn't exist and
sets `search_path` locally. This is exactly what `alembic-gauntlet` relies on when
it creates an isolated `test_mig_*` schema for each test.

For the `public` schema you can skip both steps — PostgreSQL's default
`search_path` already includes `public`.

A history that names `public` itself, in `ALTER TYPE public.job_status` or in a guard on
`table_schema = 'public'`, does not work in another schema. Set
`migration_isolation = "database"` on the test class: each test then migrates `public` of a
database of its own, and `env.py` gets `target_schema = "public"`. See
[Configuration](configuration.md#migration_isolation).

## Extensions and other schemas

The isolated schema is the only one on the `search_path` by default. An extension, though,
lives in one schema per database, usually `public`, and the isolated schema cannot get a
copy of its own: once `pg_trgm` or `vector` is installed in `public`, a migration in the
isolated schema cannot see its operator classes and types. A revision that runs
`CREATE EXTENSION IF NOT EXISTS pg_trgm` and then builds a `gin_trgm_ops` index fails with
`operator class "gin_trgm_ops" does not exist`, and a `vector` column with
`type "vector" does not exist`. In CI that is the usual state, because the database is
often migrated in `public` before the tests run.

Put `public` on the path after the isolated schema:

```python
class TestMigrations(MigrationTestBase):
    migration_search_path_extra = ("public",)
```

The runner passes the schemas to `env.py` as `config.attributes["search_path_extra"]`,
and the `env.py` above builds `SET LOCAL search_path TO "test_mig_a1b2c3d4", "public"` from
both. In `"alembic"` transaction mode the runner sets that path itself. The drift test
reflects with the same path, and still compares only the isolated schema's tables.

The default stays strict on purpose. With `public` on the path, a table missing from the
isolated schema resolves to `public`'s copy when `public` holds the application's tables
too, so a migration that depends on a table an earlier one forgot to create can fail with a
less direct error, or pass. Add only the schemas the extensions need.

## Migrations that leave the transaction

By default the runner opens one transaction and hands `env.py` a connection inside it.
Alembic sees a transaction it did not begin and leaves it alone, so a migration that uses
`autocommit_block()` fails on `assert self._transaction is not None`, and
`transaction_per_migration` has no effect. Building an index with
`CREATE INDEX CONCURRENTLY` is the usual case:

```python
def upgrade() -> None:
    op.execute("CREATE INDEX IF NOT EXISTS ix_events_user_id ON ONLY events (user_id)")
    with op.get_context().autocommit_block():
        op.execute("CREATE INDEX CONCURRENTLY events_p1_user_id_idx ON events_p1 (user_id)")
    op.execute("ALTER INDEX ix_events_user_id ATTACH PARTITION events_p1_user_id_idx")
```

For such a history, let Alembic own the transactions:

```python
class TestMigrations(MigrationTestBase):
    migration_transaction_mode = "alembic"
```

The runner then sets `search_path` to the isolated schema, followed by any
`migration_search_path_extra` schemas, for the whole session, commits,
and hands `env.py` a connection with no transaction open. Alembic begins and commits its
own transactions, as it does in production, and `transaction_per_migration` works too.
After the run the connection is closed for good, so the session-level `search_path` cannot
reach a pool.

In this mode `env.py` must not run anything on the injected connection before
`context.configure()`. SQLAlchemy 2 begins a transaction on the first statement and
Alembic takes it for the caller's again: the runner commits the whole run at the end, as in
the default mode, and `autocommit_block()` fails on the same `assert`. That
includes the `CREATE SCHEMA` and `SET LOCAL search_path` from the example above: the schema
exists and the path is set already.

```python
def run_injected(connection: Connection) -> None:
    # Nothing on the connection before configure().
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=version_table_schema,
    )
    with context.begin_transaction():
        context.run_migrations()


if config.attributes.get("connection") is not None:
    run_injected(config.attributes["connection"])
else:
    asyncio.run(run_migrations_online())
```

A failed run behaves differently too. In the default mode it rolls back. In `"alembic"`
mode whatever Alembic committed before the failure stays: inside the isolated schema it is
dropped with the schema at the end of the test, and anything a migration wrote outside the
schema stays for good.

## Advisory locks

For services with multiple replicas, take a PostgreSQL advisory lock before
running migrations to prevent concurrent execution:

```python
import hashlib

# Generate a stable 64-bit lock ID from your service name.
# Use SHA-256 (not CRC32) to minimise collision risk across services.
_hash = hashlib.sha256(b"myapp_migrations").digest()
MIGRATIONS_LOCK_ID = int.from_bytes(_hash[:8], "big", signed=True)


def do_run_migrations(connection: Connection) -> None:
    if target_schema != "public":
        from sqlalchemy import text
        connection.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{target_schema}"'))
        search_path = ", ".join(f'"{schema}"' for schema in (target_schema, *search_path_extra))
        connection.execute(text(f"SET LOCAL search_path TO {search_path}"))

    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        version_table_schema=version_table_schema,
    )
    with context.begin_transaction():
        from sqlalchemy import text
        connection.execute(text(f"SELECT pg_advisory_xact_lock({MIGRATIONS_LOCK_ID})"))
        context.run_migrations()
```

`pg_advisory_xact_lock` is released automatically when the transaction ends —
no explicit unlock needed.

## Filtering autogenerate output

If you use partitioned tables or extension-owned tables, filter them out of
`alembic revision --autogenerate` with `include_object`:

```python
from typing import Any


def include_object(
    obj: Any, name: str, type_: str, reflected: bool, compare_to: Any
) -> bool:
    if type_ == "table":
        if name == "alembic_version":
            return False
        # Exclude default partitions and auto-generated partition tables
        if "_default" in name or "partitioned_default" in name:
            return False
    if type_ == "index":
        if hasattr(obj, "table") and obj.table is not None:
            if "_default" in obj.table.name or "partitioned_default" in obj.table.name:
                return False
    return True
```

Pass it to `context.configure`:

```python
context.configure(
    connection=connection,
    target_metadata=target_metadata,
    version_table_schema=version_table_schema,
    include_object=include_object,
    include_schemas=False,
)
```

`test_migrations_up_to_date` ignores these options by default. Set
`migration_diff_use_env_options = True` on the test class to make it compare the way
`alembic check` does with this `env.py`; see
[Configuration](configuration.md#migration_diff_use_env_options).

## Loading database credentials

`env.py` is responsible for building the database URL. A common pattern is to
load settings from environment variables via a Pydantic settings model:

```python
import os
from pydantic import BaseModel
from pydantic_settings import BaseSettings


class DBSettings(BaseSettings):
    host: str = "localhost"
    port: int = 5432
    user: str
    password: str
    name: str

    model_config = {"env_prefix": "DB_"}

    def to_async_dsn(self) -> str:
        return f"postgresql+asyncpg://{self.user}:{self.password}@{self.host}:{self.port}/{self.name}"


db_settings = DBSettings()
```

Then in `run_migrations_online`:

```python
async def run_migrations_online() -> None:
    from sqlalchemy.ext.asyncio import create_async_engine
    from sqlalchemy.pool import NullPool

    engine = create_async_engine(db_settings.to_async_dsn(), poolclass=NullPool)
    async with engine.connect() as conn:
        await conn.run_sync(do_run_migrations)
    await engine.dispose()
```

Use `NullPool` in migrations — you never want migration connections to be reused
or kept alive after the migration completes.
