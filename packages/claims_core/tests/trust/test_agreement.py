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


def test_aggregate_votes_per_field_and_a_failed_run_counts_against_agreement():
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
    assert len(by_name["plumber_invoice.total_amount"].run_ids) == 2  # successful runs only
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


def model_run(model, output):
    return ExtractionRun(
        document_id=uuid4(),
        model=model,
        prompt_version="extract-v2",
        run_index=1,
        output=output,
        error=None if output is not None else "LLM call failed",
    )


def voted(runs, name="total_amount"):
    fields = aggregate_document_runs(
        "C", DocType.PLUMBER_INVOICE, runs, created_by="system:test", planned=3
    )
    return next(f for f in fields if f.field_name == f"plumber_invoice.{name}")


def test_two_of_three_models_agree():
    f = voted(
        [
            model_run("g", {"total_amount": 5.0}),
            model_run("c", {"total_amount": 9.0}),
            model_run("o", {"total_amount": 9.0}),
        ]
    )
    assert (f.value, f.agreement) == (9.0, 2 / 3)


def test_three_way_split_keeps_gemini():
    f = voted(
        [
            model_run("g", {"total_amount": 1.0}),
            model_run("c", {"total_amount": 2.0}),
            model_run("o", {"total_amount": 3.0}),
        ]
    )
    assert (f.value, f.agreement) == (1.0, 1 / 3)


def test_split_with_gemini_failed_keeps_claude():
    f = voted(
        [
            model_run("g", None),
            model_run("c", {"total_amount": 2.0}),
            model_run("o", {"total_amount": 3.0}),
        ]
    )
    assert (f.value, f.agreement) == (2.0, 1 / 3)


def test_failed_call_is_a_disagreeing_vote_not_a_null_vote():
    f = voted(
        [
            model_run("g", {"total_amount": None}),
            model_run("c", None),
            model_run("o", {"total_amount": None}),
        ]
    )
    assert (f.value, f.agreement) == (None, 2 / 3)
    f = voted(
        [
            model_run("g", {"total_amount": 4.0}),
            model_run("c", None),
            model_run("o", {"total_amount": 4.0}),
        ]
    )
    assert f.agreement == 2 / 3
    assert len(f.run_ids) == 2


def test_majority_with_planned_votes():
    assert majority([1, 1], planned=3) == (1, 2 / 3)
    assert majority([], planned=3) == (None, 0.0)
