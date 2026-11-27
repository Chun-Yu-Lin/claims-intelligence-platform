import psycopg
import pytest

from claims_core.db.migrate import migrate, migration_files

pytestmark = pytest.mark.integration


def test_migration_files_are_sorted_and_numbered():
    names = [name for name, _ in migration_files()]
    assert names == sorted(names)
    assert names[0] == "0001_claims_and_status_events.sql"


def test_migrate_creates_tables_and_is_idempotent(pg_url):
    # pg_url fixture already ran migrate() once; a second run applies nothing.
    assert migrate(pg_url) == []
    with psycopg.connect(pg_url) as conn:
        tables = {
            r[0]
            for r in conn.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        }
    assert {
        "schema_migrations",
        "claims",
        "claim_status_events",
        "policies",
        "documents",
        "extraction_runs",
        "extracted_fields",
        "check_results",
        "agent_recommendations",
        "review_decisions",
        "tool_call_log",
    } <= tables
