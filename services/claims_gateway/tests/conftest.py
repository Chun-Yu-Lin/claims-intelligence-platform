from datetime import date
from decimal import Decimal

import pytest

from claims_core.adapters.embedders import FakeEmbedder
from claims_core.db.claims_repo import ClaimRepository
from claims_core.db.policy_repo import PolicyRepository
from claims_core.db.trust_repo import TrustRepository
from claims_core.domain.enums import ClaimStatus
from claims_core.domain.models import CheckResult, ExtractedField, Policy
from claims_core.reference import load_clauses
from claims_core.retrieval import PolicyIndex
from claims_gateway.gates import GateConfig
from claims_gateway.service import ClaimsService


@pytest.fixture
def service(pool):
    return ClaimsService(
        pool=pool,
        gate_config=GateConfig(),
        qa_sample_rate=0.1,
        rng=lambda: 0.99,
        policy_index=PolicyIndex.build(load_clauses(), FakeEmbedder()),
    )


@pytest.fixture
def seed_checked_claim(pool):
    """Create a policy + claim in CHECKED with all critical fields and passing checks."""

    def _seed(claim_id="CLM-00001", *, amount=1800.0, agreement=1.0, flagged=False):
        PolicyRepository(pool).upsert(
            Policy(
                policy_number="HO3-1000001",
                insured_name="Dana Whitfield",
                property_address="12 Elm St, Austin, TX 78701",
                term_start=date(2025, 6, 1),
                term_end=date(2026, 6, 1),
                coverage_a_limit=Decimal("350000"),
                deductible=Decimal("1000"),
            )
        )
        claims = ClaimRepository(pool)
        claims.create_claim(
            claim_id=claim_id,
            policy_number="HO3-1000001",
            reported_date=date(2026, 2, 16),
            cat_event_code="FREEZE-2026-02",
            actor="system:test",
        )
        claims.transition(claim_id, ClaimStatus.EXTRACTED, actor="system:test")
        values = {
            "fnol.policy_number": "HO3-1000001",
            "fnol.date_of_loss": "2026-02-15",
            "fnol.reported_date": "2026-02-16",
            "declarations.policy_number": "HO3-1000001",
            "declarations.term_start": "2025-06-01",
            "declarations.term_end": "2026-06-01",
            "declarations.coverage_a_limit": 350000.0,
            "declarations.deductible": 1000.0,
            "declarations.water_backup_sublimit": None,  # no endorsement: a legitimate null
            "plumber_invoice.service_date": "2026-02-15",
            "plumber_invoice.cause_category": "sudden_discharge",
            "plumber_invoice.leak_duration_days": 0,
            "plumber_invoice.total_amount": amount / 4,
            "mitigation_invoice.start_date": "2026-02-16",
            "mitigation_invoice.total_amount": amount / 2,
            "repair_estimate.subtotal": round(amount / 4 / 1.0825, 2),
            "repair_estimate.tax": round(amount / 4 - amount / 4 / 1.0825, 2),
            "repair_estimate.total_amount": amount / 4,
        }
        trust = TrustRepository(pool)
        trust.save_fields(
            [
                ExtractedField(
                    claim_id=claim_id,
                    field_name=k,
                    value=v,
                    agreement=agreement,
                    created_by="system:test",
                )
                for k, v in values.items()
            ]
        )
        trust.save_checks(
            [
                CheckResult(
                    claim_id=claim_id,
                    check_id="rule.loss_within_policy_term",
                    passed=not flagged,
                    reason="seeded",
                )
            ]
        )
        claims.transition(claim_id, ClaimStatus.CHECKED, actor="system:test")
        return claim_id

    return _seed
