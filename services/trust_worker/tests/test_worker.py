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
        "total_amount": 800.0,
    },
    b"mitig": {"start_date": "2026-02-16", "end_date": "2026-02-20", "total_amount": 2400.0},
    b"estim": {
        "estimate_date": "2026-02-22",
        "line_items": [{"amount": 1000.0}],
        "subtotal": 1000.0,
        "tax": 82.5,
        "total_amount": 1082.5,
    },
    b"notes": {"inspection_date": "2026-02-18", "affected_rooms": ["kitchen"]},
    b"photo": {"room": "kitchen", "damage_type": "water_stain", "standing_water": False},
}
DOCS = [
    (b"fnol", "fnol.pdf", DocType.FNOL),
    (b"decl", "declarations.pdf", DocType.DECLARATIONS),
    (b"plumb", "plumber_invoice.pdf", DocType.PLUMBER_INVOICE),
    (b"mitig", "mitigation_invoice.pdf", DocType.MITIGATION_INVOICE),
    (b"estim", "repair_estimate.pdf", DocType.REPAIR_ESTIMATE),
    (b"notes", "adjuster_notes.pdf", DocType.ADJUSTER_NOTES),
    (b"photo", "photo_1.jpg", DocType.PHOTO),
]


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
    for data, name, doc_type in DOCS:
        uri = store.put(name, data)
        trust.add_document(
            Document(
                claim_id="CLM-00001",
                doc_type=doc_type,
                uri=uri,
                sha256=f"{data.hex():0<64}"[:64],
                page_count=1,
            )
        )
    llm = FakeLLMClient(lambda req: json.dumps(TRUTH[req.document]))
    configs = [
        ExtractionConfig(
            model=m, temperature=None, pricing=Pricing(0.10, 0.50), backoff_seconds=0.0
        )
        for m in ("fake-gemini", "fake-claude", "fake-openai")
    ]
    return WorkerDeps(
        pool=pool,
        claims=claims,
        trust=trust,
        store=store,
        llm=llm,
        configs=configs,
        owner="test-worker",
        concurrency=4,
    )


def test_run_once_takes_a_claim_to_checked(deps):
    assert run_once(deps) is True
    assert deps.claims.get_claim("CLM-00001").status == ClaimStatus.CHECKED
    fields = deps.trust.latest_fields("CLM-00001")
    assert fields["plumber_invoice.total_amount"].value == 800.0
    assert fields["photo_1.room"].value == "kitchen"
    assert fields["repair_estimate.total_amount"].agreement == 1.0
    checks = {c.check_id: c for c in deps.trust.checks_for_claim("CLM-00001")}
    assert len(checks) == 6
    assert all(c.passed for c in checks.values()), {k: c.reason for k, c in checks.items()}
    assert len(deps.llm.requests) == 21  # 7 docs x 3 models
    assert {r.model for r in deps.llm.requests} == {"fake-gemini", "fake-claude", "fake-openai"}
    photo_requests = [r for r in deps.llm.requests if r.document == b"photo"]
    assert {r.mime_type for r in photo_requests} == {"image/jpeg"}
    assert run_once(deps) is False  # queue empty


def test_one_provider_failing_is_a_disagreeing_vote(deps):
    def claude_down_on_plumber(req):
        if req.document == b"plumb" and req.model == "fake-claude":
            return TimeoutError("down")
        return json.dumps(TRUTH[req.document])

    deps.llm = FakeLLMClient(claude_down_on_plumber)
    run_once(deps)
    assert deps.claims.get_claim("CLM-00001").status == ClaimStatus.CHECKED
    fields = deps.trust.latest_fields("CLM-00001")
    assert fields["plumber_invoice.total_amount"].value == 800.0
    assert fields["plumber_invoice.total_amount"].agreement == 2 / 3
    assert fields["fnol.policy_number"].agreement == 1.0


def test_every_provider_failing_on_a_document_fails_the_claim_then_retries(deps):
    def plumber_down(req):
        if req.document == b"plumb":
            return TimeoutError("down")
        return json.dumps(TRUTH[req.document])

    deps.llm = FakeLLMClient(plumber_down)
    run_once(deps)
    claim = deps.claims.get_claim("CLM-00001")
    assert claim.status == ClaimStatus.FAILED and claim.attempts == 1

    healthy = FakeLLMClient(lambda req: json.dumps(TRUTH[req.document]))
    deps.llm = healthy
    run_once(deps)  # requeues FAILED -> RECEIVED, then processes
    assert deps.claims.get_claim("CLM-00001").status == ClaimStatus.CHECKED
    assert len(healthy.requests) == 3  # failed runs were not saved; the others were reused
