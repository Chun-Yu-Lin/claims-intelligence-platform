from collections.abc import Sequence
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from claims_core.db.tx import transaction
from claims_core.domain.models import CheckResult, Document, ExtractedField, ExtractionRun

_RUN_COLS = (
    "run_id, document_id, model, prompt_version, run_index, output, error,"
    " input_tokens, output_tokens, cost_usd, latency_ms"
)


class TrustRepository:
    def __init__(self, pool: ConnectionPool):
        self._pool = pool

    def add_document(self, doc: Document, *, conn: psycopg.Connection | None = None) -> None:
        with transaction(self._pool, conn) as c:
            c.execute(
                "INSERT INTO documents (document_id, claim_id, doc_type, uri, sha256, page_count)"
                " VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (claim_id, sha256) DO NOTHING",
                (
                    doc.document_id,
                    doc.claim_id,
                    str(doc.doc_type),
                    doc.uri,
                    doc.sha256,
                    doc.page_count,
                ),
            )

    def documents_for_claim(self, claim_id: str) -> list[Document]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT document_id, claim_id, doc_type, uri, sha256, page_count"
                " FROM documents WHERE claim_id = %s ORDER BY doc_type, uri",
                (claim_id,),
            ).fetchall()
        return [Document(**r) for r in rows]

    def find_run(
        self, document_id: UUID, model: str, prompt_version: str, run_index: int
    ) -> ExtractionRun | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                f"SELECT {_RUN_COLS} FROM extraction_runs WHERE document_id = %s"
                " AND model = %s AND prompt_version = %s AND run_index = %s",
                (document_id, model, prompt_version, run_index),
            ).fetchone()
        return ExtractionRun(**row) if row else None

    def save_run(self, run: ExtractionRun) -> None:
        with transaction(self._pool) as c:
            c.execute(
                f"INSERT INTO extraction_runs ({_RUN_COLS})"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                " ON CONFLICT (document_id, model, prompt_version, run_index) DO NOTHING",
                (
                    run.run_id,
                    run.document_id,
                    run.model,
                    run.prompt_version,
                    run.run_index,
                    Jsonb(run.output) if run.output is not None else None,
                    run.error,
                    run.input_tokens,
                    run.output_tokens,
                    run.cost_usd,
                    run.latency_ms,
                ),
            )

    def save_fields(
        self, fields: Sequence[ExtractedField], *, conn: psycopg.Connection | None = None
    ) -> None:
        with transaction(self._pool, conn) as c:
            for f in fields:
                c.execute(
                    "INSERT INTO extracted_fields"
                    " (claim_id, field_name, value, agreement, run_ids, version, created_by)"
                    " SELECT %s, %s, %s, %s, %s, COALESCE(MAX(version), 0) + 1, %s"
                    " FROM extracted_fields WHERE claim_id = %s AND field_name = %s",
                    (
                        f.claim_id,
                        f.field_name,
                        Jsonb(f.value),
                        f.agreement,
                        list(f.run_ids),
                        f.created_by,
                        f.claim_id,
                        f.field_name,
                    ),
                )

    def latest_fields(self, claim_id: str) -> dict[str, ExtractedField]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT ON (field_name)"
                " claim_id, field_name, value, agreement, run_ids, version, created_by"
                " FROM extracted_fields WHERE claim_id = %s"
                " ORDER BY field_name, version DESC",
                (claim_id,),
            ).fetchall()
        return {r["field_name"]: ExtractedField(**r) for r in rows}

    def save_checks(
        self, checks: Sequence[CheckResult], *, conn: psycopg.Connection | None = None
    ) -> None:
        with transaction(self._pool, conn) as c:
            for ch in checks:
                c.execute(
                    "INSERT INTO check_results (claim_id, check_id, passed, reason, fields)"
                    " VALUES (%s, %s, %s, %s, %s)",
                    (ch.claim_id, ch.check_id, ch.passed, ch.reason, list(ch.fields)),
                )

    def checks_for_claim(self, claim_id: str) -> list[CheckResult]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT DISTINCT ON (check_id) claim_id, check_id, passed, reason, fields"
                " FROM check_results WHERE claim_id = %s ORDER BY check_id, id DESC",
                (claim_id,),
            ).fetchall()
        return [CheckResult(**r) for r in rows]
