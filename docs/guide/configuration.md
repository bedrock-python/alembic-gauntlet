# Configuration

`alembic-gauntlet` provides several configuration options to customize test behavior.

## Required fixtures

### orm_metadata

**Purpose**: Provides SQLAlchemy metadata for schema consistency checks.

```python
from sqlalchemy import MetaData
import pytest


@pytest.fixture
def orm_metadata(self) -> MetaData:
    from myapp.db import Base
    return Base.metadata
```

**When to use**: Always required for `test_migrations_up_to_date`, `test_check_constraints_match`,
`test_enum_values_match` and `test_naming_conventions`.

### migration_db_url

**Purpose**: Database connection URL for running migrations.

```python
@pytest.fixture(scope="session")
def migration_db_url(self) -> str:
    return "postgresql+asyncpg://user:pass@localhost:5432/testdb"
```

**Scope**: Typically `session` to reuse the database URL across all tests.

**Formats**: name the driver your application runs its migrations with, and have it installed:

- `postgresql+asyncpg://user:pass@host:port/dbname`
- `postgresql+psycopg://user:pass@host:port/dbname` (psycopg 3, async mode)
- `postgresql+psycopg2://user:pass@host:port/dbname`, or another driver with no async mode

A driverless `postgresql://user:pass@host:port/dbname` selects SQLAlchemy's default, which is
psycopg2 before SQLAlchemy 2.1 and psycopg since.

### Drivers with no async mode

With a sync driver such as psycopg2, `migration_engine` is a plain `sqlalchemy.Engine` instead
of an `AsyncEngine`. The inherited tests need nothing else, and `pytest-asyncio` in auto mode is
still required: the tests are `async def` either way. In a test of your own, use the engine
without `await`, and still await the library's functions, which take both kinds:

```python
from sqlalchemy import Engine, text


async def test_backfill(self, alembic_config, migration_engine: Engine, isolated_migration_schema: str) -> None:
    await run_alembic_upgrade(migration_engine, alembic_config, target_schema=isolated_migration_schema)

    with migration_engine.connect() as conn:
        count = conn.scalar(text(f'SELECT count(*) FROM "{isolated_migration_schema}".users'))
    assert count == 0
```

Use the driver production uses. psycopg2 puts the parameters into the statement on the client,
asyncpg and psycopg send them to the server apart from it, so a statement can work with one and
fail with the other.

## Optional fixtures

### alembic_config

**Purpose**: Customize Alembic configuration.

```python
from alembic.config import Config


@pytest.fixture
def alembic_config(self) -> Config:
    config = Config("alembic.ini")
    config.set_main_option("script_location", "myapp/migrations")
    return config
```

**Default behavior**: Automatically discovers `alembic.ini` in project root.

**Use cases**:
- Non-standard Alembic config location
- Dynamic configuration per environment
- Multiple migration directories

### migration_engine

**Purpose**: Provide a custom engine for migrations, an `AsyncEngine` or a plain `Engine`.

```python
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


@pytest.fixture
async def migration_engine(self, migration_db_url: str) -> AsyncEngine:
    engine = create_async_engine(
        migration_db_url,
        poolclass=NullPool,
        echo=True,  # Log all SQL
    )
    try:
        yield engine
    finally:
        await engine.dispose()
```

**Use cases**:
- Custom pool configuration
- SQL query logging
- Connection middleware

With [`migration_isolation = "database"`](#migration_isolation) build the engine from the
`isolated_migration_db_url` fixture instead of `migration_db_url`.

### isolated_migration_db_url

**Purpose**: The URL the default `migration_engine` connects to. It is `migration_db_url`, or a
fresh database with [`migration_isolation = "database"`](#migration_isolation). Override it to
prepare that database, for example to install an extension the migrations expect to find:

```python
from collections.abc import AsyncGenerator

from alembic_gauntlet import create_isolated_migration_database


@pytest.fixture
async def isolated_migration_db_url(self, migration_db_url: str) -> AsyncGenerator[str, None]:
    async for url in create_isolated_migration_database(migration_db_url):
        engine = create_async_engine(url, poolclass=NullPool)
        async with engine.begin() as conn:
            await conn.execute(text("CREATE EXTENSION vector"))
        await engine.dispose()
        yield url
```

## Class attributes

### migration_isolation

**Purpose**: Choose what keeps the tests apart: a schema per test, or a database per test.

```python
from typing import ClassVar, Literal


class TestMyMigrations(MigrationTestBase):
    migration_isolation: ClassVar[Literal["schema", "database"]] = "database"
```

**Default**: `"schema"`: each test migrates a `test_mig_*` schema in the database of
`migration_db_url`.

**`"database"`**: each test creates an empty `test_mig_*` database on the same server, migrates
`public` there and drops the database at the end. Use it when the history names `public`
itself, which in a schema of its own points at the wrong place:

- `op.sync_enum_values("public", ...)` from alembic-postgresql-enum
- `ALTER TYPE public.job_status ...`, or `schema="public"` in an operation
- a guard with `WHERE table_schema = 'public'`

It also suits a history that creates other schemas or extensions, which the default leaves in
the shared database. `env.py` sees `target_schema = "public"` and takes the path it takes in
production.

**Cost**:

- The role in `migration_db_url` needs `CREATEDB`, and the server PostgreSQL 13 or newer.
- Creating and dropping a database takes longer than a schema, some tenths of a second per test.
- The database is a copy of `template1`, so nothing from the database in `migration_db_url` is
  there. Prepare it in [`isolated_migration_db_url`](#isolated_migration_db_url) if the
  migrations expect something they do not create.

The tests downgrade `public` to base here, so they first check that `migration_engine` connects
to the new database and raise `RuntimeError` when it does not. The database in
`migration_db_url` is only used to create and drop the other one. Any other value raises
`ValueError`.

### migration_diff_ignore_tables

**Purpose**: Ignore specific tables in the schema consistency, CHECK constraint, enum and
naming checks.

```python
from typing import ClassVar


class TestMyMigrations(MigrationTestBase):
    migration_diff_ignore_tables: ClassVar[list[str]] = ["events_default"]
```

**Default**: `[]`. Alembic's version table is always left out, under the name `env.py` gives it.

**Use cases**:
- Partitioned tables not managed by Alembic
- External tables (e.g., PostGIS extension tables)
- Temporary tables

### migration_diff_compare_server_default

**Purpose**: Compare server defaults in `test_migrations_up_to_date`.

```python
from typing import ClassVar


class TestMyMigrations(MigrationTestBase):
    migration_diff_compare_server_default: ClassVar[bool] = True
```

**Default**: `False` — Alembic's `compare_metadata()` skips server defaults unless asked,
so a migration that says `server_default=sa.text("false")` where the model says
`text("true")` passes the diff test until you turn this on.

**What agrees**: on PostgreSQL, Alembic compares the two texts and, when they differ, asks
the server whether the expressions are equal, so the spelling rarely matters:

| Database default | Model spellings that agree |
|------------------|----------------------------|
| `true` | `text("true")`, `sa.true()`, `"true"`, `text("TRUE")`, `"1"` |
| `now()` | `func.now()`, `text("now()")`, `text("CURRENT_TIMESTAMP")`, `func.current_timestamp()` |
| `0` | `"0"`, `text("0")`, `"'0'"` |
| `'pending'::character varying` | `"pending"`, `text("'pending'")` |
| `'{}'::jsonb` | `text("'{}'::jsonb")`, `text("'{}'")`, `"{}"` |
| `gen_random_uuid()` | `text("gen_random_uuid()")`, `func.gen_random_uuid()` |

**What is reported**:
- A different value: `false` in the database, `text("true")` in the model
- Two different volatile functions: `clock_timestamp()` against `now()`
- A default on one side only — a Python-side `default=True` in the model is not a server
  default, so a migration with `server_default` and a model without one is drift

A serial or identity primary key is never compared.

### migration_diff_use_env_options

**Purpose**: Compare in `test_migrations_up_to_date` with the options your `env.py` passes to
`context.configure()`, so the test reports what `alembic check` would.

```python
from typing import ClassVar


class TestMyMigrations(MigrationTestBase):
    migration_diff_use_env_options: ClassVar[bool] = True
```

**Default**: `False`: the test compares with Alembic's defaults, and `compare_type`,
`compare_server_default`, `include_object`, `include_name` and `include_schemas` from `env.py`
have no effect.

**`True`**: after the upgrade the test runs `env.py` once more, with the comparison in place of
the migrations, and takes every comparison option from there. Use it when the project already
filters autogenerate, for example with `include_object` for raw-SQL indexes or with
`compare_type=False`.

What stays the same:

- The comparison is against the `orm_metadata` fixture, not `target_metadata` from `env.py`.
- Only the isolated schema's tables are compared. With `include_schemas=True` the other
  schemas `env.py` lets through are compared too, except those of tests running in parallel.
  They are shared by every test on the database.
- `migration_diff_ignore_tables` is applied to the result.
- `migration_diff_compare_server_default = True` turns the server default comparison on when
  `env.py` leaves it off. A callable in `env.py` is kept.

`process_revision_directives` is not called: `alembic check` runs that hook on the revision it
would generate, and here there is none. The CHECK constraint, enum and naming tests do not use
these options. An `env.py` that never calls `context.run_migrations()` raises `RuntimeError`.

### migration_transaction_mode

**Purpose**: Choose who owns the transactions while the tests upgrade and downgrade.

```python
from typing import ClassVar, Literal


class TestMyMigrations(MigrationTestBase):
    migration_transaction_mode: ClassVar[Literal["outer", "alembic"]] = "alembic"
```

**Default**: `"outer"`: every upgrade and downgrade runs inside one transaction the
runner opens, and a failed run rolls back.

**`"alembic"`**: `env.py` gets a connection with no transaction open, so Alembic begins and
commits its own. Use it when a migration has to leave the transaction:
`autocommit_block()` with `CREATE INDEX CONCURRENTLY`, a commit between steps, or
`transaction_per_migration`. `env.py` must then run nothing on the injected connection
before `context.configure()`; see
[Migrations that leave the transaction](env-py.md#migrations-that-leave-the-transaction).

Any other value raises `ValueError`. The runners take the same choice as
`transaction_mode=` when you call them yourself.

### migration_search_path_extra

**Purpose**: Put more schemas on the `search_path` after the isolated schema, for objects
the migrations use but do not create there, such as an extension's types and operator
classes.

```python
from typing import ClassVar


class TestMyMigrations(MigrationTestBase):
    migration_search_path_extra: ClassVar[tuple[str, ...]] = ("public",)
```

**Default**: `()`: the `search_path` holds the isolated schema alone. A table missing from
it cannot resolve to a copy in another schema, so a migration that depends on it fails
where it should.

**`("public",)`**: an extension lives in one schema per database, usually `public`, and the
isolated schema cannot get its own copy. Without `public` on the path, a revision that runs
`CREATE EXTENSION IF NOT EXISTS pg_trgm` and then builds a `gin_trgm_ops` index fails with
`operator class "gin_trgm_ops" does not exist` when the extension is already installed,
and a `vector` column with `type "vector" does not exist`. The cost: when `public` holds
the application's tables too, a name missing from the isolated schema now resolves to
`public`'s copy, and a bug can fail with a less direct error, or not at all.

The schemas are quoted and validated like the isolated schema. In `"alembic"` mode the
runner sets the path itself; in the default mode `env.py` builds it from
`config.attributes["search_path_extra"]`, see
[Extensions and other schemas](env-py.md#extensions-and-other-schemas). The drift test uses
the same path and still compares only the isolated schema's tables. The runners take the same schemas as `search_path_extra=` when you call
them yourself.

### migration_stairway_from

**Purpose**: Start the stairway above old revisions whose downgrades are known to be broken.

```python
from typing import ClassVar


class TestMyMigrations(MigrationTestBase):
    migration_stairway_from: ClassVar[str | None] = "2441b7ff5da9"
```

**Default**: `None`: the stairway and the full downgrade test every revision.

**A revision id**: the oldest revision whose downgrade is tested. Everything below it is
applied and never downgraded: `test_stairway_upgrade_downgrade` upgrades through it, and
`test_downgrade_all_the_way` stops once the named revision is unapplied. The other tests do
not change. `"head"` tests the newest revision alone.

"Below" means the ancestors of the revision, the ones it `depends_on` included. A revision on
a sibling branch is not an ancestor and is still tested, so to skip both sides of an old
branch name the merge that joins them, or a revision above it. An id that does not exist
raises Alembic's `CommandError`.

The old revisions still have to upgrade from an empty schema. A history that starts from
`create_all()` and `alembic stamp` cannot be replayed, and this attribute does not help it.

### allowed_index_prefixes

**Purpose**: Allowed prefixes for index names.

```python
class TestMyMigrations(MigrationTestBase):
    allowed_index_prefixes: ClassVar[list[str]] = ["idx_", "uq_", "ix_"]
```

**Default**: `["idx_", "uq_"]`

**Examples**:
- `idx_users_email` ✅
- `uq_users_email` ✅
- `ix_users_email` ✅ (if `"ix_"` is in the list)
- `users_email_idx` ❌ (wrong location)

### allowed_index_suffixes

**Purpose**: Allowed suffixes for index names.

```python
class TestMyMigrations(MigrationTestBase):
    allowed_index_suffixes: ClassVar[list[str]] = ["_idx", "_pkey", "_key", "_uniq"]
```

**Default**: `["_idx", "_pkey", "_key"]`

**Examples**:
- `users_email_idx` ✅
- `users_pkey` ✅
- `users_email_key` ✅
- `users_email_index` ❌ (wrong suffix)

### allowed_fk_prefixes

**Purpose**: Allowed prefixes for foreign key names.

```python
class TestMyMigrations(MigrationTestBase):
    allowed_fk_prefixes: ClassVar[list[str]] = ["fk_"]
```

**Default**: `["fk_"]`

**Examples**:
- `fk_profiles_user_id_users` ✅
- `profiles_user_id_fkey` ❌ (no prefix match, checked against suffixes)

### allowed_fk_suffixes

**Purpose**: Allowed suffixes for foreign key names.

```python
class TestMyMigrations(MigrationTestBase):
    allowed_fk_suffixes: ClassVar[list[str]] = ["_fkey", "_fk"]
```

**Default**: `["_fkey"]`

**Examples**:
- `profiles_user_id_fkey` ✅
- `profiles_user_id_fk` ✅ (if `"_fk"` is in the list)
- `profiles_user_id_foreign` ❌

### allowed_check_prefixes / allowed_check_suffixes

**Purpose**: Allowed prefixes and suffixes for CHECK constraint names.

```python
class TestMyMigrations(MigrationTestBase):
    allowed_check_prefixes: ClassVar[list[str]] = ["chk_"]
    allowed_check_suffixes: ClassVar[list[str]] = ["_check"]
```

**Defaults**: prefixes `["chk_"]`, suffixes `[]`

**Examples**:
- `chk_orders_amount_positive` ✅
- `orders_amount_check` ❌ (no suffix in defaults — add `"_check"` to enable)

### allowed_uq_prefixes / allowed_uq_suffixes

**Purpose**: Allowed prefixes and suffixes for UNIQUE constraint names.

```python
class TestMyMigrations(MigrationTestBase):
    allowed_uq_prefixes: ClassVar[list[str]] = ["uq_"]
    allowed_uq_suffixes: ClassVar[list[str]] = ["_key"]
```

**Defaults**: prefixes `["uq_"]`, suffixes `[]`

**Examples**:
- `uq_users_email` ✅
- `users_email_key` ❌ (no suffix in defaults — add `"_key"` to enable)

### allowed_pk_prefixes / allowed_pk_suffixes

**Purpose**: Allowed prefixes and suffixes for PRIMARY KEY constraint names.

```python
class TestMyMigrations(MigrationTestBase):
    allowed_pk_prefixes: ClassVar[list[str]] = ["pk_"]
    allowed_pk_suffixes: ClassVar[list[str]] = ["_pkey"]
```

**Defaults**: prefixes `["pk_"]`, suffixes `["_pkey"]`

**Examples**:
- `pk_users` ✅
- `users_pkey` ✅
- `users_pk` ❌

## Auto-deriving rules from MetaData.naming_convention

If your SQLAlchemy `MetaData` already carries a `naming_convention`, you don't
need to set any class attributes — `alembic-gauntlet` extracts the rules
automatically.

```python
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
        return Base.metadata  # naming rules derived automatically — no class attrs needed
```

### Resolution order (last wins)

| Layer | Source | Notes |
|-------|--------|-------|
| 1 | Built-in defaults | Always present as a baseline |
| 2 | `MetaData.naming_convention` | Replaces both lists of a category whose template has a literal prefix or suffix |
| 3 | Explicit class attributes | Always wins, one list at a time — set only what you want to override |

Layer 2 extracts the literal prefix (text before the first `%(`) and the literal
suffix (text after the last `)s`) from each template. Fully dynamic templates
like `"%(table_name)s_%(column_0_name)s"` produce no prefix or suffix and are
silently ignored, and their category keeps the defaults.

A template sets the whole rule for its category. With `"fk": "fk_%(table_name)s_%(column_0_name)s"`
the foreign key rules are prefixes `["fk_"]` and suffixes `[]`: the default `_fkey` suffix is
dropped, so a constraint PostgreSQL named itself, like `orders_user_id_fkey`, fails the test.
That name differs from the one your models produce, and an `op.drop_constraint()` that uses
the convention's name will not find it. If you have such constraints and want to accept them
anyway, add the suffix back explicitly:

```python
class TestMyMigrations(MigrationTestBase):
    allowed_fk_suffixes: ClassVar[list[str]] = ["_fkey"]
    allowed_pk_suffixes: ClassVar[list[str]] = ["_pkey"]
```

## Complete example

```python
import pytest
from typing import ClassVar
from alembic.config import Config
from alembic_gauntlet import MigrationTestBase
from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool


@pytest.mark.integration
class TestMyMigrations(MigrationTestBase):
    """Fully configured migration tests."""

    # Customize ignored tables
    migration_diff_ignore_tables: ClassVar[list[str]] = [
        "alembic_version",
        "spatial_ref_sys",  # PostGIS table
        "events_default",   # Partitioned table
    ]

    # Customize naming conventions
    allowed_index_prefixes: ClassVar[list[str]] = ["idx_", "uq_", "ix_"]
    allowed_index_suffixes: ClassVar[list[str]] = ["_idx", "_pkey", "_key", "_uniq"]
    allowed_fk_suffixes: ClassVar[list[str]] = ["_fkey", "_fk"]

    @pytest.fixture
    def orm_metadata(self) -> MetaData:
        from myapp.db import Base
        return Base.metadata

    @pytest.fixture(scope="session")
    def migration_db_url(self) -> str:
        # Use environment variable in CI
        import os
        return os.getenv(
            "TEST_DB_URL",
            "postgresql+asyncpg://postgres:postgres@localhost:5432/test_db"
        )

    @pytest.fixture
    def alembic_config(self) -> Config:
        config = Config("alembic.ini")
        # Override script location if needed
        config.set_main_option("script_location", "myapp/alembic")
        return config

    @pytest.fixture
    async def migration_engine(self, migration_db_url: str) -> AsyncEngine:
        engine = create_async_engine(
            migration_db_url,
            poolclass=NullPool,
            echo=False,  # Set to True to debug SQL
        )
        try:
            yield engine
        finally:
            await engine.dispose()
```

## Environment-specific configuration

### Development vs CI

```python
import os
import pytest


@pytest.fixture(scope="session")
def migration_db_url(self) -> str:
    if os.getenv("CI"):
        # CI environment (GitHub Actions, GitLab CI, etc.)
        return "postgresql+asyncpg://postgres:postgres@postgres:5432/test_db"
    else:
        # Local development
        return "postgresql+asyncpg://postgres:postgres@localhost:5432/test_db"
```

### Multiple databases

The target has to be PostgreSQL — schema isolation, the reserved-word lookup through
`pg_get_keywords()` and `DROP SCHEMA ... CASCADE` have no equivalent elsewhere, and a
`cockroachdb+asyncpg` URL does not even reach the database (`NoSuchModuleError: Can't load
plugin: sqlalchemy.dialects:cockroachdb.asyncpg`). Parametrise over PostgreSQL databases
or server versions instead:

```python
@pytest.fixture(scope="session", params=["primary", "reporting"])
def migration_db_url(self, request) -> str:
    db_urls = {
        "primary": "postgresql+asyncpg://user:pass@localhost:5432/primary_test",
        "reporting": "postgresql+asyncpg://user:pass@localhost:5432/reporting_test",
    }
    return db_urls[request.param]
```

## Disabling specific tests

### Skip naming convention test

```python
@pytest.mark.skip(reason="Custom naming conventions not yet enforced")
async def test_naming_conventions(self, *args, **kwargs):
    pass
```

### Skip stairway test for specific revision

When the broken downgrades are all at the old end of the history, set
[`migration_stairway_from`](#migration_stairway_from) instead. For one revision in the middle:

```python
async def test_stairway_upgrade_downgrade(
    self,
    isolated_migration_schema: str,
    migration_engine: AsyncEngine,
    alembic_config: Config,
) -> None:
    """Override to skip problematic revisions."""
    revisions = get_all_revisions(alembic_config)  # plain call: this one is sync
    
    for revision in revisions:
        if revision == "abc123":  # Skip specific revision
            continue
        
        # Run stairway test for this revision
        await run_alembic_upgrade(
            migration_engine,
            alembic_config,
            target_schema=isolated_migration_schema,
            revision=revision,
        )
        await run_alembic_downgrade(
            migration_engine,
            alembic_config,
            target_schema=isolated_migration_schema,
            revision="-1",
        )
        await run_alembic_upgrade(
            migration_engine,
            alembic_config,
            target_schema=isolated_migration_schema,
            revision=revision,
        )
```

## Pytest markers

### Custom markers for migration tests

```toml
# pyproject.toml
[tool.pytest.ini_options]
markers = [
    "integration: integration tests requiring database",
    "migrations: migration-specific tests",
    "slow: slow tests that may take several seconds",
]
```

```python
@pytest.mark.integration
@pytest.mark.migrations
@pytest.mark.slow
class TestMyMigrations(MigrationTestBase):
    ...
```

Run only migration tests:

```bash
pytest -m migrations
```

## Parallel execution

`alembic-gauntlet` supports parallel test execution with `pytest-xdist`:

```bash
pip install pytest-xdist
pytest -n auto tests/migrations/
```

Each test gets an isolated PostgreSQL schema, so tests don't interfere.

**Note**: Requires unique schema names per test run (handled automatically).

## Logging and debugging

### Enable SQL logging

```python
@pytest.fixture
async def migration_engine(self, migration_db_url: str) -> AsyncEngine:
    engine = create_async_engine(
        migration_db_url,
        poolclass=NullPool,
        echo=True,  # Log all SQL statements
    )
    try:
        yield engine
    finally:
        await engine.dispose()
```

### Enable Alembic logging

```python
import logging


@pytest.fixture(autouse=True)
def setup_logging(self):
    logging.basicConfig(level=logging.DEBUG)
    logging.getLogger("alembic").setLevel(logging.DEBUG)
```

## Next steps

- [Configuring env.py](env-py.md) — connect alembic-gauntlet to your migrations
- [Advanced usage](advanced.md) — custom validations, mixins
- [API reference](../reference/index.md) — complete API docs
