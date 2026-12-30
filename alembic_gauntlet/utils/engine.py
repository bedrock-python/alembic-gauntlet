"""Engines for async drivers, and for drivers that have no async mode."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from typing import Any, TypeVar

from sqlalchemy import create_engine
from sqlalchemy.engine import URL, Connection, Engine, make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

_T = TypeVar("_T")


@asynccontextmanager
async def _open_engine(url: str | URL, **options: Any) -> AsyncGenerator[AsyncEngine | Engine, None]:
    # NullPool: a connection must not outlive the test that opened it.
    url = make_url(url)
    # psycopg has both modes under one name; this picks the async one, as create_async_engine does.
    if url.get_dialect().get_async_dialect_cls(url).is_async:
        async_engine = create_async_engine(url, poolclass=NullPool, **options)
        try:
            yield async_engine
        finally:
            await async_engine.dispose()
        return

    engine = create_engine(url, poolclass=NullPool, **options)
    try:
        yield engine
    finally:
        engine.dispose()


async def _run_on_connection(
    engine: AsyncEngine | Engine, fn: Callable[[Connection], _T], *, begin: bool = False
) -> _T:
    # A sync engine blocks the event loop, which nothing else in a migration test is using.
    if isinstance(engine, AsyncEngine):
        async with engine.begin() if begin else engine.connect() as conn:
            return await conn.run_sync(fn)
    with engine.begin() if begin else engine.connect() as sync_conn:
        return fn(sync_conn)
