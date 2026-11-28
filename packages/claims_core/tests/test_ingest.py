import json
from datetime import date

import pytest

from claims_core.adapters.local_object_store import LocalObjectStore
from claims_core.db.claims_repo import ClaimRepository
from claims_core.db.policy_repo import PolicyRepository
from claims_core.db.trust_repo import TrustRepository
from claims_core.domain.enums import ClaimStatus
from claims_core.ingest import ingest

pytestmark = pytest.mark.integration

POLICY = {
    "policy_number": "HO3-1000001",
    "insured_name": "Dana Whitfield",
    "property_address": "12 Elm St, Austin, TX 78701",
    "term_start": "2025-06-01",
    "term_end": "2026-06-01",
    "form": "HO-3",
    "coverage_a_limit": "350000",
    "deductible": "1000",
    "endorsements": [],
}


def make_dataset(root):
    claim_dir = root / "claims" / "CLM-00001"
    claim_dir.mkdir(parents=True)
    (claim_dir / "fnol.pdf").write_bytes(b"%PDF fnol")
    (claim_dir / "declarations.pdf").write_bytes(b"%PDF decl")
    (root / "policies.jsonl").write_text(json.dumps(POLICY) + "\n")
    entry = {
        "claim_id": "CLM-00001",
        "policy_number": "HO3-1000001",
        "reported_date": "2026-02-16",
        "cat_event_code": "FREEZE-2026-02",
        "scenario": "burst_pipe",
        "truth_path": "claims/CLM-00001/truth.json",
        "documents": [
            {"doc_type": "fnol", "path": "claims/CLM-00001/fnol.pdf", "page_count": 1},
            {
                "doc_type": "declarations",
                "path": "claims/CLM-00001/declarations.pdf",
                "page_count": 1,
            },
        ],
    }
    (root / "manifest.jsonl").write_text(json.dumps(entry) + "\n")
    return root


def test_ingest_creates_policies_claims_and_documents_once(pool, tmp_path):
    data = make_dataset(tmp_path / "v1")
    store = LocalObjectStore(tmp_path / "store")

    report = ingest(data, pool=pool, store=store)
    assert report.created == ["CLM-00001"] and report.skipped == []

    claim = ClaimRepository(pool).get_claim("CLM-00001")
    assert claim.status == ClaimStatus.RECEIVED
    assert claim.reported_date == date(2026, 2, 16)
    assert PolicyRepository(pool).get("HO3-1000001") is not None
    docs = TrustRepository(pool).documents_for_claim("CLM-00001")
    assert sorted(d.doc_type.value for d in docs) == ["declarations", "fnol"]
    assert store.get(docs[0].uri).startswith(b"%PDF")

    again = ingest(data, pool=pool, store=store)
    assert again.created == [] and again.skipped == ["CLM-00001"]


def test_ingest_filters_by_split_and_limit(pool, tmp_path):
    data = make_dataset(tmp_path / "v2")
    first = json.loads((data / "manifest.jsonl").read_text())
    entries = [
        {**first, "claim_id": "CLM-00001", "split": "dev"},
        {**first, "claim_id": "CLM-00002", "split": "dev"},
        {**first, "claim_id": "CLM-00003", "split": "test"},
    ]
    (data / "manifest.jsonl").write_text("".join(json.dumps(e) + "\n" for e in entries))
    store = LocalObjectStore(tmp_path / "store")
    report = ingest(data, pool=pool, store=store, split="dev", limit=1)
    assert report.created == ["CLM-00001"]
    assert ClaimRepository(pool).get_claim("CLM-00003") is None
