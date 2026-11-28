from datetime import date
from decimal import Decimal

import pytest

from claims_core.db.claims_repo import ClaimRepository
from claims_core.db.policy_repo import PolicyRepository
from claims_core.db.trust_repo import TrustRepository
from claims_core.domain.enums import DocType
from claims_core.domain.models import Document, Policy

pytestmark = pytest.mark.integration


def test_policy_sublimit_round_trips(pool):
    repo = PolicyRepository(pool)
    policy = Policy(
        policy_number="HO3-2000001",
        insured_name="Ana Ortiz",
        property_address="1 Oak St, Austin, TX 78701",
        term_start=date(2025, 6, 1),
        term_end=date(2026, 6, 1),
        coverage_a_limit=Decimal("300000"),
        deductible=Decimal("1000"),
        endorsements=("HO 04 95",),
        water_backup_sublimit=Decimal("10000"),
    )
    repo.upsert(policy)
    got = repo.get("HO3-2000001")
    assert got.water_backup_sublimit == Decimal("10000.00")
    assert got.endorsements == ("HO 04 95",)
    repo.upsert(policy.model_copy(update={"water_backup_sublimit": None}))
    assert repo.get("HO3-2000001").water_backup_sublimit is None


def test_photos_come_back_in_uri_order(pool):
    ClaimRepository(pool).create_claim(
        claim_id="CLM-00009",
        policy_number="HO3-2000001",
        reported_date=date(2026, 2, 16),
        cat_event_code=None,
        actor="system:test",
    )
    repo = TrustRepository(pool)
    for n in (3, 1, 2):
        repo.add_document(
            Document(
                claim_id="CLM-00009",
                doc_type=DocType.PHOTO,
                uri=f"file:///x/photo_{n}.jpg",
                sha256=f"{n}" * 64,
                page_count=1,
            )
        )
    docs = repo.documents_for_claim("CLM-00009")
    assert [d.uri.rsplit("/", 1)[1] for d in docs] == ["photo_1.jpg", "photo_2.jpg", "photo_3.jpg"]
