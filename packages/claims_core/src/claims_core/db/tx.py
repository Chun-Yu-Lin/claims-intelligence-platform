from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from psycopg_pool import ConnectionPool


@contextmanager
def transaction(
    pool: ConnectionPool, conn: psycopg.Connection | None = None
) -> Iterator[psycopg.Connection]:
    """Yield the caller's connection unchanged, or a fresh one inside its own transaction."""
    if conn is not None:
        yield conn
        return
    with pool.connection() as own, own.transaction():
        yield own
