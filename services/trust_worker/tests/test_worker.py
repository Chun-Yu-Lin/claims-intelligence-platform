import json
from datetime import date

import pytest

from claims_core.adapters.fake_llm import FakeLLMClient
from claims_core.adapters.local_object_store import LocalObjectStore
from claims_core.db.claims_repo import ClaimRepository
from claims_core.db.trust_repo import TrustRepository
from claims_core.domain.enums import ClaimStatus, DocType
from claims_core.domain.models import Document
from claims_core.trust.extractor import ExtractionConfig, Pricing
from trust_worker.worker import WorkerDeps, run_once

pytestmark = pytest.mark.integration

TRUTH = {
    b"fnol": {
        "policy_number": "HO3-1000001",
        "date_of_loss": "2026-02-15",
        "reported_date": "2026-02-16",
        "affected_rooms": ["kitchen"],
    },
    b"decl": {
        "policy_number": "HO3-1000001",
        "term_start": "2025-06-01",
        "term_end": "2026-06-01",
        "coverage_a_limit": 350000,
        "deductible": 1000,
    },
    b"plumb": {
        "service_date": "2026-02-15",
        "cause_category": "sudden_discharge",
        "leak_duration_days": 0,
        "total_amount": 1800.0,
    },
}


@pytest.fixture
def deps(pool, tmp_path):
    store = LocalObjectStore(tmp_path)
    claims, trust = ClaimRepository(pool), TrustRepository(pool)
    claims.create_claim(
        claim_id="CLM-00001",
        policy_number="HO3-1000001",
        reported_date=date(2026, 2, 16),
        cat_event_code=None,
        actor="system:test",
    )
    for key, doc_type in [
        (b"fnol", DocType.FNOL),
        (b"decl", DocType.DECLARATIONS),
        (b"plumb", DocType.PLUMBER_INVOICE),
    ]:
        uri = store.put(f"{key.decode()}.pdf", key)
        trust.add_document(
            Document(
                claim_id="CLM-00001",
                doc_type=doc_type,
                uri=uri,
                sha256=f"{key.hex():0<64}"[:64],
                page_count=1,
            )
        )
    llm = FakeLLMClient(lambda req: json.dumps(TRUTH[req.document]))
    config = ExtractionConfig(
        model="fake", temperature=1.0, pricing=Pricing(0.3, 2.5), backoff_seconds=0.0
    )
    return WorkerDeps(
        pool=pool,
        claims=claims,
        trust=trust,
        store=store,
        llm=llm,
        config=config,
        runs_per_doc=3,
        owner="test-worker",
    )


def test_run_once_takes_a_claim_to_checked(deps):
    assert run_once(deps) is True
    assert deps.claims.get_claim("CLM-00001").status == ClaimStatus.CHECKED
    fields = deps.trust.latest_fields("CLM-00001")
    assert fields["plumber_invoice.total_amount"].value == 1800.0
    assert fields["plumber_invoice.total_amount"].agreement == 1.0
    assert all(c.passed for c in deps.trust.checks_for_claim("CLM-00001"))
    assert len(deps.llm.requests) == 9  # 3 docs x 3 runs
    assert run_once(deps) is False  # queue empty


def test_llm_outage_fails_the_claim_then_retry_uses_cached_runs(deps):
    calls = {"n": 0}

    def flaky(req):
        calls["n"] += 1
        if req.document == b"plumb":
            return TimeoutError("down")
        return json.dumps(TRUTH[req.document])

    deps.llm = FakeLLMClient(flaky)
    run_once(deps)
    claim = deps.claims.get_claim("CLM-00001")
    assert claim.status == ClaimStatus.FAILED and claim.attempts == 1

    healthy = FakeLLMClient(lambda req: json.dumps(TRUTH[req.document]))
    deps.llm = healthy
    run_once(deps)  # requeues FAILED -> RECEIVED, then processes
    assert deps.claims.get_claim("CLM-00001").status == ClaimStatus.CHECKED
    # fnol and declarations runs were cached; only the 3 plumber runs were redone
    assert len(healthy.requests) == 3
