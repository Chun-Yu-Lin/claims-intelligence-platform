import psycopg
from psycopg_pool import ConnectionPool

from claims_core.db.tx import transaction
from claims_core.domain.models import Policy

_COLS = (
    "policy_number, insured_name, property_address, term_start, term_end, form,"
    " coverage_a_limit, deductible, endorsements, water_backup_sublimit"
)


class PolicyRepository:
    def __init__(self, pool: ConnectionPool):
        self._pool = pool

    def upsert(self, policy: Policy, *, conn: psycopg.Connection | None = None) -> None:
        with transaction(self._pool, conn) as c:
            c.execute(
                f"INSERT INTO policies ({_COLS})"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"
                " ON CONFLICT (policy_number) DO UPDATE SET"
                " insured_name = EXCLUDED.insured_name,"
                " property_address = EXCLUDED.property_address,"
                " term_start = EXCLUDED.term_start, term_end = EXCLUDED.term_end,"
                " form = EXCLUDED.form, coverage_a_limit = EXCLUDED.coverage_a_limit,"
                " deductible = EXCLUDED.deductible, endorsements = EXCLUDED.endorsements,"
                " water_backup_sublimit = EXCLUDED.water_backup_sublimit,"
                " updated_at = now()",
                (
                    policy.policy_number,
                    policy.insured_name,
                    policy.property_address,
                    policy.term_start,
                    policy.term_end,
                    policy.form,
                    policy.coverage_a_limit,
                    policy.deductible,
                    list(policy.endorsements),
                    policy.water_backup_sublimit,
                ),
            )

    def get(self, policy_number: str) -> Policy | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                f"SELECT {_COLS} FROM policies WHERE policy_number = %s", (policy_number,)
            ).fetchone()
        return Policy(**row) if row else None
