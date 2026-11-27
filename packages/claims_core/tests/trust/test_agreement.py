from uuid import uuid4

import pytest

from claims_core.domain.enums import DocType
from claims_core.domain.models import ExtractionRun
from claims_core.trust.agreement import aggregate_document_runs, majority, normalise


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("HO3-1000001 ", "ho3-1000001"),
        ("Main  bathroom", "main bathroom"),
        (1234.5, 1234.50),
        (1000, 1000.0),
        (["Kitchen", "hallway"], ["hallway", "kitchen"]),
    ],
)
def test_normalise_treats_cosmetic_differences_as_equal(a, b):
    assert normalise(a) == normalise(b)


def test_majority_counts_agreement_and_prefers_first_on_ties():
    assert majority(["2026-02-15", "2026-02-15", "2026-02-14"]) == ("2026-02-15", 2 / 3)
    assert majority(["a", "b", "c"]) == ("a", 1 / 3)
    assert majority([None, None, None]) == (None, 1.0)


def run(output, error=None):
    return ExtractionRun(
        document_id=uuid4(), model="m", prompt_version="p", run_index=1, output=output, error=error
    )


def test_aggregate_votes_per_field_and_failed_runs_vote_none():
    runs = [
        run({"total_amount": 950.0, "cause_category": "sudden_discharge"}),
        run({"total_amount": 950.0, "cause_category": "sudden_discharge"}),
        run(None, error="invalid output"),
    ]
    fields = aggregate_document_runs(
        "CLM-1", DocType.PLUMBER_INVOICE, runs, created_by="system:test"
    )
    by_name = {f.field_name: f for f in fields}
    assert by_name["plumber_invoice.total_amount"].value == 950.0
    assert by_name["plumber_invoice.total_amount"].agreement == pytest.approx(2 / 3)
    assert by_name["plumber_invoice.invoice_number"].value is None
    assert len(by_name["plumber_invoice.total_amount"].run_ids) == 3
    assert len(fields) == 6  # one per PlumberInvoiceExtraction field


def test_aggregate_uses_the_doc_key_for_photos():
    runs = [run({"room": "kitchen", "damage_type": "mold", "standing_water": False})] * 3
    fields = aggregate_document_runs(
        "CLM-1", DocType.PHOTO, runs, created_by="system:test", key="photo_2"
    )
    assert {f.field_name for f in fields} == {
        "photo_2.room",
        "photo_2.damage_type",
        "photo_2.standing_water",
    }
