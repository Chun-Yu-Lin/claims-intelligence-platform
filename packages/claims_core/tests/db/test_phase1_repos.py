from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest

from claims_core.db.claims_repo import ClaimRepository
from claims_core.db.decision_repo import DecisionRepository
from claims_core.db.policy_repo import PolicyRepository
from claims_core.db.trust_repo import TrustRepository
from claims_core.domain.enums import CoveragePosition, DocType, ReviewAction, Route
from claims_core.domain.models import (
    AgentRecommendation,
    CheckResult,
    Document,
    ExtractedField,
    ExtractionRun,
    Policy,
    ReviewDecision,
)

pytestmark = pytest.mark.integration
SHA = "a" * 64


@pytest.fixture
def claim(pool):
    return ClaimRepository(pool).create_claim(
        claim_id="CLM-00001",
        policy_number="HO3-1000001",
        reported_date=date(2026, 2, 16),
        cat_event_code="FREEZE-2026-02",
        actor="system:test",
    )


def test_policy_upsert_and_get(pool):
    repo = PolicyRepository(pool)
    policy = Policy(
        policy_number="HO3-1000001",
        insured_name="Dana Whitfield",
        property_address="12 Elm St, Austin, TX 78701",
        term_start=date(2025, 6, 1),
        term_end=date(2026, 6, 1),
        coverage_a_limit=Decimal("350000"),
        deductible=Decimal("1000"),
    )
    repo.upsert(policy)
    repo.upsert(policy.model_copy(update={"deductible": Decimal("2500")}))
    assert repo.get("HO3-1000001").deductible == Decimal("2500.00")
    assert repo.get("missing") is None


def test_documents_and_idempotent_runs(pool, claim):
    repo = TrustRepository(pool)
    doc = Document(
        claim_id=claim.claim_id, doc_type=DocType.FNOL, uri="file:///x", sha256=SHA, page_count=1
    )
    repo.add_document(doc)
    repo.add_document(doc.model_copy(update={"document_id": uuid4()}))  # same sha: ignored
    docs = repo.documents_for_claim(claim.claim_id)
    assert [d.document_id for d in docs] == [doc.document_id]
    assert docs[0].doc_type == DocType.FNOL

    run = ExtractionRun(
        document_id=doc.document_id,
        model="m",
        prompt_version="p",
        run_index=1,
        output={"policy_number": "HO3-1000001"},
        cost_usd=Decimal("0.0001"),
    )
    repo.save_run(run)
    repo.save_run(run.model_copy(update={"run_id": uuid4()}))  # same key: ignored
    found = repo.find_run(doc.document_id, "m", "p", 1)
    assert found.run_id == run.run_id and found.output == {"policy_number": "HO3-1000001"}
    assert repo.find_run(doc.document_id, "m", "p", 2) is None


def test_fields_are_versioned_and_latest_wins(pool, claim):
    repo = TrustRepository(pool)
    field = ExtractedField(
        claim_id=claim.claim_id,
        field_name="fnol.date_of_loss",
        value="2026-02-15",
        agreement=2 / 3,
        created_by="system:test",
    )
    repo.save_fields([field])
    repo.save_fields(
        [
            field.model_copy(
                update={"value": "2026-02-14", "agreement": 1.0, "created_by": "human:reviewer"}
            )
        ]
    )
    latest = repo.latest_fields(claim.claim_id)
    assert latest["fnol.date_of_loss"].value == "2026-02-14"
    assert latest["fnol.date_of_loss"].version == 2


def test_checks_latest_per_check_id(pool, claim):
    repo = TrustRepository(pool)
    repo.save_checks(
        [
            CheckResult(
                claim_id=claim.claim_id,
                check_id="rule.a",
                passed=False,
                reason="bad",
                fields=("fnol.date_of_loss",),
            )
        ]
    )
    repo.save_checks(
        [CheckResult(claim_id=claim.claim_id, check_id="rule.a", passed=True, reason="ok")]
    )
    checks = repo.checks_for_claim(claim.claim_id)
    assert [(c.check_id, c.passed) for c in checks] == [("rule.a", True)]


def test_recommendation_decision_and_tool_log(pool, claim):
    repo = DecisionRepository(pool)
    rec = AgentRecommendation(
        claim_id=claim.claim_id,
        route=Route.FAST_TRACK,
        coverage_position=CoveragePosition.COVERED,
        cited_clauses=("SEC1-COV-A",),
        rationale="Burst pipe.",
        model="gemini",
        prompt_version="agent-v1",
    )
    repo.insert_recommendation(rec, [{"name": "g", "passed": True, "detail": ""}])
    stored = repo.latest_recommendation(claim.claim_id)
    assert stored.recommendation == rec
    assert stored.gate_results == [{"name": "g", "passed": True, "detail": ""}]

    decision = ReviewDecision(
        claim_id=claim.claim_id,
        reviewer="human:reviewer",
        action=ReviewAction.APPROVE,
        final_route=Route.FAST_TRACK,
        final_coverage=CoveragePosition.COVERED,
        reason="Looks right",
    )
    repo.insert_decision(decision)
    assert repo.latest_decision(claim.claim_id) == decision

    repo.log_tool_call(
        role="core_agent", tool="get_claim", args_sha256="b" * 64, status="ok", latency_ms=3
    )
    with pool.connection() as conn:
        assert conn.execute("SELECT count(*) AS n FROM tool_call_log").fetchone()["n"] == 1
