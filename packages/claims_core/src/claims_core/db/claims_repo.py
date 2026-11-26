from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date

import psycopg
from psycopg_pool import ConnectionPool

from claims_core.domain.enums import ClaimStatus
from claims_core.domain.lifecycle import assert_transition
from claims_core.domain.models import Claim, ClaimStatusEvent

# Enums are always passed to psycopg as str(...): psycopg dumps a bare Enum by *name*,
# which differs from the value for enums like DocType ("FNOL" vs "fnol").
_CLAIM_COLS = "claim_id, policy_number, reported_date, cat_event_code, status, attempts"


class ClaimNotFound(LookupError):
    pass


def _to_claim(row: dict) -> Claim:
    return Claim(**{k: row[k] for k in Claim.model_fields})


class ClaimRepository:
    def __init__(self, pool: ConnectionPool):
        self._pool = pool

    @contextmanager
    def _tx(self, conn: psycopg.Connection | None) -> Iterator[psycopg.Connection]:
        """Use the caller's connection/transaction, or open our own."""
        if conn is not None:
            yield conn
            return
        with self._pool.connection() as own, own.transaction():
            yield own

    def create_claim(
        self,
        *,
        claim_id: str,
        policy_number: str,
        reported_date: date,
        cat_event_code: str | None,
        actor: str,
        conn: psycopg.Connection | None = None,
    ) -> Claim:
        with self._tx(conn) as conn:
            row = conn.execute(
                "INSERT INTO claims"
                " (claim_id, policy_number, reported_date, cat_event_code, status)"
                f" VALUES (%s, %s, %s, %s, %s) RETURNING {_CLAIM_COLS}",
                (claim_id, policy_number, reported_date, cat_event_code, str(ClaimStatus.RECEIVED)),
            ).fetchone()
            conn.execute(
                "INSERT INTO claim_status_events (claim_id, from_status, to_status, actor, reason)"
                " VALUES (%s, NULL, %s, %s, 'created')",
                (claim_id, str(ClaimStatus.RECEIVED), actor),
            )
        return _to_claim(row)

    def get_claim(self, claim_id: str) -> Claim | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                f"SELECT {_CLAIM_COLS} FROM claims WHERE claim_id = %s", (claim_id,)
            ).fetchone()
        return _to_claim(row) if row else None

    def list_by_status(self, statuses: Sequence[ClaimStatus]) -> list[Claim]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                f"SELECT {_CLAIM_COLS} FROM claims WHERE status = ANY(%s)"
                " ORDER BY created_at, claim_id",
                ([str(s) for s in statuses],),
            ).fetchall()
        return [_to_claim(r) for r in rows]

    def transition(
        self,
        claim_id: str,
        to: ClaimStatus,
        *,
        actor: str,
        reason: str = "",
        conn: psycopg.Connection | None = None,
    ) -> Claim:
        with self._tx(conn) as c:
            row = c.execute(
                "SELECT status FROM claims WHERE claim_id = %s FOR UPDATE", (claim_id,)
            ).fetchone()
            if row is None:
                raise ClaimNotFound(claim_id)
            current = ClaimStatus(row["status"])
            failed_from = None
            if current == ClaimStatus.FAILED:
                last = c.execute(
                    "SELECT from_status FROM claim_status_events"
                    " WHERE claim_id = %s AND to_status = %s ORDER BY event_id DESC LIMIT 1",
                    (claim_id, str(ClaimStatus.FAILED)),
                ).fetchone()
                failed_from = ClaimStatus(last["from_status"])
            assert_transition(current, to, failed_from=failed_from)
            updated = c.execute(
                "UPDATE claims SET status = %s,"
                " attempts = attempts + CASE WHEN %s THEN 1 ELSE 0 END,"
                " lease_owner = NULL, lease_expires_at = NULL, updated_at = now()"
                f" WHERE claim_id = %s RETURNING {_CLAIM_COLS}",
                (str(to), to == ClaimStatus.FAILED, claim_id),
            ).fetchone()
            c.execute(
                "INSERT INTO claim_status_events (claim_id, from_status, to_status, actor, reason)"
                " VALUES (%s, %s, %s, %s, %s)",
                (claim_id, str(current), str(to), actor, reason),
            )
        return _to_claim(updated)

    def lease_next(
        self, statuses: Sequence[ClaimStatus], *, owner: str, lease_seconds: int = 600
    ) -> Claim | None:
        with self._tx(None) as conn:
            row = conn.execute(
                "UPDATE claims SET lease_owner = %(owner)s,"
                " lease_expires_at = now() + make_interval(secs => %(secs)s),"
                " updated_at = now()"
                " WHERE claim_id = ("
                "   SELECT claim_id FROM claims"
                "   WHERE status = ANY(%(statuses)s)"
                "     AND (lease_expires_at IS NULL OR lease_expires_at < now())"
                "   ORDER BY created_at, claim_id"
                "   FOR UPDATE SKIP LOCKED LIMIT 1)"
                f" RETURNING {_CLAIM_COLS}",
                {"owner": owner, "secs": lease_seconds, "statuses": [str(s) for s in statuses]},
            ).fetchone()
        return _to_claim(row) if row else None

    def requeue_failed(self, *, max_attempts: int, actor: str) -> list[str]:
        with self._pool.connection() as conn:
            ids = [
                r["claim_id"]
                for r in conn.execute(
                    "SELECT claim_id FROM claims WHERE status = %s AND attempts < %s"
                    " ORDER BY created_at, claim_id",
                    (str(ClaimStatus.FAILED), max_attempts),
                ).fetchall()
            ]
        requeued = []
        for claim_id in ids:
            with self._tx(None) as conn:
                last = conn.execute(
                    "SELECT from_status FROM claim_status_events"
                    " WHERE claim_id = %s AND to_status = %s ORDER BY event_id DESC LIMIT 1",
                    (claim_id, str(ClaimStatus.FAILED)),
                ).fetchone()
                self.transition(
                    claim_id,
                    ClaimStatus(last["from_status"]),
                    actor=actor,
                    reason="automatic retry",
                    conn=conn,
                )
            requeued.append(claim_id)
        return requeued

    def status_history(self, claim_id: str) -> list[ClaimStatusEvent]:
        with self._pool.connection() as conn:
            rows = conn.execute(
                "SELECT claim_id, from_status, to_status, actor, reason, created_at"
                " FROM claim_status_events WHERE claim_id = %s ORDER BY event_id",
                (claim_id,),
            ).fetchall()
        return [ClaimStatusEvent(**r) for r in rows]
