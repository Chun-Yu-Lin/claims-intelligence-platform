from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from claims_core.db.tx import transaction
from claims_core.domain.models import AgentRecommendation, ReviewDecision


@dataclass(frozen=True)
class StoredRecommendation:
    recommendation: AgentRecommendation
    gate_results: list[dict[str, Any]]


class DecisionRepository:
    def __init__(self, pool: ConnectionPool):
        self._pool = pool

    def insert_recommendation(
        self,
        rec: AgentRecommendation,
        gate_results: Sequence[Mapping[str, Any]],
        *,
        conn: psycopg.Connection | None = None,
    ) -> None:
        with transaction(self._pool, conn) as c:
            c.execute(
                "INSERT INTO agent_recommendations (recommendation_id, claim_id, route,"
                " coverage_position, cited_clauses, rationale, model, prompt_version, gate_results)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                (
                    rec.recommendation_id,
                    rec.claim_id,
                    str(rec.route),
                    str(rec.coverage_position),
                    list(rec.cited_clauses),
                    rec.rationale,
                    rec.model,
                    rec.prompt_version,
                    Jsonb([dict(g) for g in gate_results]),
                ),
            )

    def latest_recommendation(self, claim_id: str) -> StoredRecommendation | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT recommendation_id, claim_id, route, coverage_position, cited_clauses,"
                " rationale, model, prompt_version, gate_results FROM agent_recommendations"
                " WHERE claim_id = %s ORDER BY created_at DESC LIMIT 1",
                (claim_id,),
            ).fetchone()
        if row is None:
            return None
        gates = row.pop("gate_results")
        return StoredRecommendation(AgentRecommendation(**row), gates)

    def insert_decision(
        self, decision: ReviewDecision, *, conn: psycopg.Connection | None = None
    ) -> None:
        with transaction(self._pool, conn) as c:
            c.execute(
                "INSERT INTO review_decisions (decision_id, claim_id, reviewer, action,"
                " final_route, final_coverage, reason) VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (
                    decision.decision_id,
                    decision.claim_id,
                    decision.reviewer,
                    str(decision.action),
                    str(decision.final_route),
                    str(decision.final_coverage),
                    decision.reason,
                ),
            )

    def latest_decision(self, claim_id: str) -> ReviewDecision | None:
        with self._pool.connection() as conn:
            row = conn.execute(
                "SELECT decision_id, claim_id, reviewer, action, final_route, final_coverage,"
                " reason FROM review_decisions WHERE claim_id = %s"
                " ORDER BY created_at DESC LIMIT 1",
                (claim_id,),
            ).fetchone()
        return ReviewDecision(**row) if row else None

    def log_tool_call(
        self, *, role: str, tool: str, args_sha256: str, status: str, latency_ms: int
    ) -> None:
        with transaction(self._pool) as c:
            c.execute(
                "INSERT INTO tool_call_log (role, tool, args_sha256, status, latency_ms)"
                " VALUES (%s, %s, %s, %s, %s)",
                (role, tool, args_sha256, status, latency_ms),
            )
