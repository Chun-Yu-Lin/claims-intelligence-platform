import hashlib
import json
import random
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict
from typing import Any

from psycopg_pool import ConnectionPool

from claims_core.db.claims_repo import ClaimNotFound, ClaimRepository
from claims_core.db.decision_repo import DecisionRepository
from claims_core.db.policy_repo import PolicyRepository
from claims_core.db.trust_repo import TrustRepository
from claims_core.domain.enums import ClaimStatus
from claims_core.domain.models import AgentRecommendation, ReviewDecision
from claims_core.reference import PolicyClause, load_clauses
from claims_core.retrieval import PolicyIndex, SearchHit
from claims_gateway.gates import GateConfig, evaluate_gates, is_straight_through
from claims_gateway.schemas import (
    CheckView,
    ClaimView,
    DecisionInput,
    DecisionView,
    FieldView,
    GateView,
    QueueItem,
    RecommendationInput,
    RecommendationOutcome,
    RecommendationView,
)

AGENT_ACTOR = "agent:core"
GATEWAY_ACTOR = "system:gateway"


class InvalidState(Exception):
    pass


class UnknownClause(ValueError):
    pass


class ClaimsService:
    def __init__(
        self,
        *,
        pool: ConnectionPool,
        gate_config: GateConfig,
        qa_sample_rate: float,
        rng: Callable[[], float] = random.random,
        policy_index: PolicyIndex | None = None,
    ):
        self.pool = pool
        self._policy_index = policy_index
        self._claims = ClaimRepository(pool)
        self._policies = PolicyRepository(pool)
        self._trust = TrustRepository(pool)
        self._decisions = DecisionRepository(pool)
        self._clauses = load_clauses()
        self._clause_ids = {c.clause_id for c in self._clauses}
        self._gates = gate_config
        self._qa_rate = qa_sample_rate
        self._rng = rng

    @contextmanager
    def audit(self, role: str, tool: str, args: Mapping[str, Any]) -> Iterator[None]:
        digest = hashlib.sha256(json.dumps(args, sort_keys=True, default=str).encode()).hexdigest()
        start, status = time.perf_counter(), "ok"
        try:
            yield
        except Exception as exc:
            status = f"error:{type(exc).__name__}"
            raise
        finally:
            self._decisions.log_tool_call(
                role=role,
                tool=tool,
                args_sha256=digest,
                status=status,
                latency_ms=int((time.perf_counter() - start) * 1000),
            )

    def _require(self, claim_id: str):
        claim = self._claims.get_claim(claim_id)
        if claim is None:
            raise ClaimNotFound(claim_id)
        return claim

    def get_claim_view(self, claim_id: str) -> ClaimView:
        claim = self._require(claim_id)
        stored = self._decisions.latest_recommendation(claim_id)
        decision = self._decisions.latest_decision(claim_id)
        return ClaimView(
            claim_id=claim.claim_id,
            policy_number=claim.policy_number,
            reported_date=claim.reported_date,
            cat_event_code=claim.cat_event_code,
            status=claim.status,
            policy=self._policies.get(claim.policy_number),
            fields=[
                FieldView(
                    field_name=f.field_name, value=f.value, agreement=f.agreement, version=f.version
                )
                for f in sorted(
                    self._trust.latest_fields(claim_id).values(), key=lambda f: f.field_name
                )
            ],
            checks=[
                CheckView(check_id=c.check_id, passed=c.passed, reason=c.reason)
                for c in self._trust.checks_for_claim(claim_id)
            ],
            recommendation=None
            if stored is None
            else RecommendationView(
                route=stored.recommendation.route,
                coverage_position=stored.recommendation.coverage_position,
                cited_clauses=list(stored.recommendation.cited_clauses),
                rationale=stored.recommendation.rationale,
                model=stored.recommendation.model,
                prompt_version=stored.recommendation.prompt_version,
                gate_results=[GateView(**g) for g in stored.gate_results],
            ),
            decision=None
            if decision is None
            else DecisionView(
                reviewer=decision.reviewer,
                action=decision.action,
                final_route=decision.final_route,
                final_coverage=decision.final_coverage,
                reason=decision.reason,
            ),
        )

    def policy_clauses(self) -> list[PolicyClause]:
        return list(self._clauses)

    def search_policy(self, query: str, k: int = 5) -> list[SearchHit]:
        if self._policy_index is None:
            raise RuntimeError("policy search is not configured")
        return self._policy_index.search(query, k=max(1, min(k, 10)))

    def record_recommendation(
        self, claim_id: str, inp: RecommendationInput, *, model: str, prompt_version: str
    ) -> RecommendationOutcome:
        claim = self._require(claim_id)
        if claim.status != ClaimStatus.CHECKED:
            raise InvalidState(f"claim {claim_id} is {claim.status}, expected CHECKED")
        unknown = sorted(set(inp.cited_clauses) - self._clause_ids)
        if unknown:
            raise UnknownClause(f"unknown clause ids: {', '.join(unknown)}")
        rec = AgentRecommendation(
            claim_id=claim_id,
            route=inp.route,
            coverage_position=inp.coverage_position,
            cited_clauses=tuple(inp.cited_clauses),
            rationale=inp.rationale,
            model=model,
            prompt_version=prompt_version,
        )
        gates = evaluate_gates(
            rec,
            self._trust.latest_fields(claim_id),
            self._trust.checks_for_claim(claim_id),
            self._gates,
        )
        straight = is_straight_through(gates)
        with self.pool.connection() as conn, conn.transaction():
            self._decisions.insert_recommendation(rec, [asdict(g) for g in gates], conn=conn)
            self._claims.transition(
                claim_id,
                ClaimStatus.AGENT_REVIEWED,
                actor=AGENT_ACTOR,
                reason=f"{rec.route}/{rec.coverage_position}",
                conn=conn,
            )
            if straight:
                self._claims.transition(
                    claim_id,
                    ClaimStatus.STRAIGHT_THROUGH,
                    actor=GATEWAY_ACTOR,
                    reason="all gates passed",
                    conn=conn,
                )
                final = (
                    ClaimStatus.QA_SAMPLED
                    if self._rng() < self._qa_rate
                    else ClaimStatus.CLOSED_TRIAGE
                )
                self._claims.transition(
                    claim_id, final, actor=GATEWAY_ACTOR, reason="qa sampling", conn=conn
                )
            else:
                failed = ", ".join(g.name for g in gates if not g.passed)
                final = ClaimStatus.IN_REVIEW
                self._claims.transition(
                    claim_id,
                    final,
                    actor=GATEWAY_ACTOR,
                    reason=f"failed gates: {failed}",
                    conn=conn,
                )
        return RecommendationOutcome(
            claim_id=claim_id,
            status=final,
            straight_through=straight,
            gate_results=[GateView(**asdict(g)) for g in gates],
        )

    def lease_agent_work(self, owner: str) -> str | None:
        claim = self._claims.lease_next([ClaimStatus.CHECKED], owner=owner, lease_seconds=300)
        return claim.claim_id if claim else None

    def escalate(self, claim_id: str, reason: str) -> ClaimStatus:
        claim = self._claims.transition(
            claim_id,
            ClaimStatus.IN_REVIEW,
            actor=AGENT_ACTOR,
            reason=f"agent escalation: {reason}"[:500],
        )
        return claim.status

    def review_queue(self) -> list[QueueItem]:
        items = []
        for claim in self._claims.list_by_status([ClaimStatus.IN_REVIEW, ClaimStatus.QA_SAMPLED]):
            stored = self._decisions.latest_recommendation(claim.claim_id)
            items.append(
                QueueItem(
                    claim_id=claim.claim_id,
                    status=claim.status,
                    reported_date=claim.reported_date,
                    route=stored.recommendation.route if stored else None,
                    coverage_position=stored.recommendation.coverage_position if stored else None,
                )
            )
        return items

    def record_decision(self, claim_id: str, inp: DecisionInput, *, reviewer: str) -> ClaimStatus:
        claim = self._require(claim_id)
        if claim.status not in (ClaimStatus.IN_REVIEW, ClaimStatus.QA_SAMPLED):
            raise InvalidState(f"claim {claim_id} is {claim.status}, not awaiting review")
        decision = ReviewDecision(
            claim_id=claim_id,
            reviewer=reviewer,
            action=inp.action,
            final_route=inp.final_route,
            final_coverage=inp.final_coverage,
            reason=inp.reason,
        )
        with self.pool.connection() as conn, conn.transaction():
            self._decisions.insert_decision(decision, conn=conn)
            if claim.status == ClaimStatus.IN_REVIEW:
                self._claims.transition(
                    claim_id, ClaimStatus.DECIDED, actor=reviewer, reason=inp.reason, conn=conn
                )
            self._claims.transition(
                claim_id,
                ClaimStatus.CLOSED_TRIAGE,
                actor=reviewer,
                reason="review complete",
                conn=conn,
            )
        return ClaimStatus.CLOSED_TRIAGE
