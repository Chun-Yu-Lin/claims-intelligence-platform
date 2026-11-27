from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from claims_core.domain.enums import (
    ActorKind,
    ClaimStatus,
    CoveragePosition,
    DocType,
    ReviewAction,
    Route,
)
from claims_core.domain.models import (
    AgentRecommendation,
    Claim,
    ExtractedField,
    ExtractionRun,
    Policy,
    ReviewDecision,
    actor_kind,
)


def make_policy(**overrides):
    data = dict(
        policy_number="HO3-1000001",
        insured_name="Dana Whitfield",
        property_address="12 Elm St, Austin, TX 78701",
        term_start=date(2025, 6, 1),
        term_end=date(2026, 6, 1),
        coverage_a_limit=Decimal("350000"),
        deductible=Decimal("1000"),
    )
    data.update(overrides)
    return Policy(**data)


def test_policy_defaults_to_ho3_form():
    assert make_policy().form == "HO-3"


def test_policy_rejects_term_end_before_start():
    with pytest.raises(ValidationError, match="term_end must be after term_start"):
        make_policy(term_end=date(2025, 1, 1))


def test_models_are_frozen():
    claim = Claim(
        claim_id="CLM-0001",
        policy_number="HO3-1000001",
        reported_date=date(2026, 2, 16),
        status=ClaimStatus.RECEIVED,
    )
    with pytest.raises(ValidationError):
        claim.status = ClaimStatus.CHECKED


def test_extraction_run_requires_exactly_one_of_output_or_error():
    base = dict(document_id=uuid4(), model="m", prompt_version="extract-v1", run_index=1)
    ExtractionRun(**base, output={"a": 1})
    ExtractionRun(**base, output=None, error="timeout")
    with pytest.raises(ValidationError, match="exactly one of output or error"):
        ExtractionRun(**base, output=None)
    with pytest.raises(ValidationError, match="exactly one of output or error"):
        ExtractionRun(**base, output={"a": 1}, error="x")


def test_extracted_field_name_is_doc_dot_field_and_agreement_is_bounded():
    ExtractedField(
        claim_id="CLM-0001",
        field_name="fnol.date_of_loss",
        value="2026-02-15",
        agreement=1.0,
        created_by="system:trust-worker",
    )
    with pytest.raises(ValidationError):
        ExtractedField(
            claim_id="CLM-0001",
            field_name="date_of_loss",
            value="x",
            agreement=1.0,
            created_by="system:trust-worker",
        )
    with pytest.raises(ValidationError):
        ExtractedField(
            claim_id="CLM-0001",
            field_name="fnol.date_of_loss",
            value="x",
            agreement=1.5,
            created_by="system:trust-worker",
        )


def test_actor_must_be_prefixed():
    with pytest.raises(ValidationError):
        ExtractedField(
            claim_id="CLM-0001",
            field_name="fnol.date_of_loss",
            value="x",
            agreement=1.0,
            created_by="trust-worker",
        )
    with pytest.raises(ValidationError):
        ExtractedField(
            claim_id="CLM-0001",
            field_name="fnol.date_of_loss",
            value="x",
            agreement=1.0,
            created_by="robot:trust-worker",
        )


def test_actor_kind_reads_the_prefix():
    assert actor_kind("human:reviewer-1") is ActorKind.HUMAN
    assert actor_kind("system:trust-worker") is ActorKind.SYSTEM
    assert actor_kind("agent:core") is ActorKind.AGENT


def test_recommendation_must_cite_a_clause_unless_needs_info():
    common = dict(
        claim_id="CLM-0001",
        route=Route.DESK,
        rationale="Seepage over 45 days.",
        model="gemini",
        prompt_version="agent-v1",
    )
    with pytest.raises(ValidationError, match="must cite at least one clause"):
        AgentRecommendation(
            **common, coverage_position=CoveragePosition.NOT_COVERED, cited_clauses=()
        )
    AgentRecommendation(**common, coverage_position=CoveragePosition.NEEDS_INFO, cited_clauses=())


def test_review_decision_requires_a_reason():
    with pytest.raises(ValidationError):
        ReviewDecision(
            claim_id="CLM-0001",
            reviewer="human:reviewer-1",
            action=ReviewAction.OVERRIDE,
            final_route=Route.SIU,
            final_coverage=CoveragePosition.NEEDS_INFO,
            reason="",
        )


def test_doc_type_values_are_snake_case():
    assert DocType.PLUMBER_INVOICE.value == "plumber_invoice"


def test_photo_field_keys_are_allowed():
    ExtractedField(
        claim_id="CLM-0001",
        field_name="photo_2.standing_water",
        value=True,
        agreement=1.0,
        created_by="system:trust-worker",
    )


def test_policy_water_backup_sublimit_is_optional_and_positive():
    base = dict(
        policy_number="HO3-1",
        insured_name="A",
        property_address="B",
        term_start=date(2025, 6, 1),
        term_end=date(2026, 6, 1),
        coverage_a_limit=Decimal("300000"),
        deductible=Decimal("1000"),
    )
    assert Policy(**base).water_backup_sublimit is None
    assert Policy(**base, water_backup_sublimit=Decimal("10000")).water_backup_sublimit == 10000
    with pytest.raises(ValidationError):
        Policy(**base, water_backup_sublimit=Decimal("0"))
