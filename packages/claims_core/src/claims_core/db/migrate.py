"""Minimal forward-only SQL migration runner.

Applies every `NNNN_*.sql` file in claims_core.db.migrations, in name order, exactly once.
Each file runs in its own transaction. An advisory lock stops two processes migrating at once.
"""

from importlib.resources import files

import psycopg

from claims_core.settings import CoreSettings

_LOCK_ID = 727274
_PACKAGE = "claims_core.db.migrations"


def migration_files() -> list[tuple[str, str]]:
    root = files(_PACKAGE)
    return sorted(
        (entry.name, entry.read_text(encoding="utf-8"))
        for entry in root.iterdir()
        if entry.name.endswith(".sql")
    )


def migrate(url: str) -> list[str]:
    applied: list[str] = []
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " version TEXT PRIMARY KEY,"
            " applied_at TIMESTAMPTZ NOT NULL DEFAULT now())"
        )
        conn.execute("SELECT pg_advisory_lock(%s)", (_LOCK_ID,))
        try:
            done = {row[0] for row in conn.execute("SELECT version FROM schema_migrations")}
            for name, sql in migration_files():
                if name in done:
                    continue
                with conn.transaction():
                    conn.execute(sql)
                    conn.execute("INSERT INTO schema_migrations (version) VALUES (%s)", (name,))
                applied.append(name)
        finally:
            conn.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_ID,))
    return applied


def main() -> None:
    applied = migrate(CoreSettings().database_url)
    print(f"applied {len(applied)} migration(s): {', '.join(applied) or '-'}")
