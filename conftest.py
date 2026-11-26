"""Shared pytest fixtures. Integration tests get a real Postgres via testcontainers."""

from collections.abc import Iterator

import pytest


@pytest.fixture(scope="session")
def pg_url() -> Iterator[str]:
    from testcontainers.community.postgres import PostgresContainer

    from claims_core.db.migrate import migrate

    with PostgresContainer("postgres:17", driver=None) as pg:
        url = pg.get_connection_url()
        migrate(url)
        yield url


@pytest.fixture
def pool(pg_url: str):
    import psycopg

    from claims_core.db.connection import create_pool

    with psycopg.connect(pg_url, autocommit=True) as conn:
        tables = [
            r[0]
            for r in conn.execute(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
            )
        ]
        if tables:
            conn.execute(f"TRUNCATE {', '.join(tables)} RESTART IDENTITY CASCADE")
    p = create_pool(pg_url)
    try:
        yield p
    finally:
        p.close()
