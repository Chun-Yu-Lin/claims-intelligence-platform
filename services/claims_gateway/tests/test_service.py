import pytest

from claims_core.db.claims_repo import ClaimRepository
from claims_core.domain.enums import ClaimStatus, CoveragePosition, ReviewAction, Route
from claims_gateway.gates import GateConfig
from claims_gateway.schemas import DecisionInput, RecommendationInput
from claims_gateway.service import ClaimsService, InvalidState, UnknownClause

pytestmark = pytest.mark.integration

COVERED = RecommendationInput(
    route=Route.FAST_TRACK,
    coverage_position=CoveragePosition.COVERED,
    cited_clauses=["SEC1-COV-A", "SEC1-PERIL-ACCIDENTAL-DISCHARGE"],
    rationale="Sudden freeze burst; covered peril.",
)


def record(service, claim_id, inp=COVERED):
    return service.record_recommendation(
        claim_id, inp, model="gemini-test", prompt_version="agent-v1"
    )


def test_clean_claim_goes_straight_through_and_closes(service, seed_checked_claim):
    claim_id = seed_checked_claim()
    outcome = record(service, claim_id)
    assert outcome.straight_through and outcome.status == ClaimStatus.CLOSED_TRIAGE
    view = service.get_claim_view(claim_id)
    assert view.recommendation.route == Route.FAST_TRACK
    assert all(g.passed for g in view.recommendation.gate_results)
    history = [e.to_status for e in ClaimRepository(service.pool).status_history(claim_id)]
    assert history[-3:] == [
        ClaimStatus.AGENT_REVIEWED,
        ClaimStatus.STRAIGHT_THROUGH,
        ClaimStatus.CLOSED_TRIAGE,
    ]


def test_qa_sample_goes_to_review_queue(pool, seed_checked_claim):
    service = ClaimsService(
        pool=pool, gate_config=GateConfig(), qa_sample_rate=0.1, rng=lambda: 0.05
    )
    claim_id = seed_checked_claim()
    assert record(service, claim_id).status == ClaimStatus.QA_SAMPLED
    assert [q.claim_id for q in service.review_queue()] == [claim_id]


def test_failed_gate_sends_to_review(service, seed_checked_claim):
    claim_id = seed_checked_claim(agreement=2 / 3)
    outcome = record(service, claim_id)
    assert not outcome.straight_through and outcome.status == ClaimStatus.IN_REVIEW
    assert service.review_queue()[0].route == Route.FAST_TRACK


def test_denial_never_goes_straight_through(service, seed_checked_claim):
    claim_id = seed_checked_claim()
    denial = RecommendationInput(
        route=Route.DESK,
        coverage_position=CoveragePosition.NOT_COVERED,
        cited_clauses=["SEC1-EXCL-SEEPAGE"],
        rationale="Seepage.",
    )
    assert record(service, claim_id, denial).status == ClaimStatus.IN_REVIEW


def test_rejects_unknown_clause_and_wrong_state(service, seed_checked_claim):
    claim_id = seed_checked_claim()
    bad = COVERED.model_copy(update={"cited_clauses": ["MADE-UP-1"]})
    with pytest.raises(UnknownClause):
        record(service, claim_id, bad)
    record(service, claim_id)
    with pytest.raises(InvalidState):
        record(service, claim_id)  # already past CHECKED


def test_decision_closes_review(service, seed_checked_claim):
    claim_id = seed_checked_claim(flagged=True)
    record(service, claim_id)
    decision = DecisionInput(
        action=ReviewAction.OVERRIDE,
        final_route=Route.DESK,
        final_coverage=CoveragePosition.COVERED,
        reason="Check flag is a typo",
    )
    status = service.record_decision(claim_id, decision, reviewer="human:reviewer")
    assert status == ClaimStatus.CLOSED_TRIAGE
    assert service.get_claim_view(claim_id).decision.reason == "Check flag is a typo"
    assert service.review_queue() == []


def test_lease_and_escalate(service, seed_checked_claim):
    claim_id = seed_checked_claim()
    assert service.lease_agent_work("agent-1") == claim_id
    assert service.lease_agent_work("agent-2") is None
    assert service.escalate(claim_id, "tool timeout") == ClaimStatus.IN_REVIEW


def test_audit_logs_success_and_failure(service, pool):
    with service.audit("core_agent", "get_claim", {"claim_id": "x"}):
        pass
    with pytest.raises(KeyError), service.audit("core_agent", "get_claim", {"claim_id": "y"}):
        raise KeyError("y")
    with pool.connection() as conn:
        rows = conn.execute("SELECT status FROM tool_call_log ORDER BY id").fetchall()
    assert [r["status"] for r in rows] == ["ok", "error:KeyError"]
