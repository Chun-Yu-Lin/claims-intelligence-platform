from claims_core.trust.checks import (
    CHECK_DATES_IN_ORDER,
    CHECK_ESTIMATE_ARITHMETIC,
    CHECK_ESTIMATE_SUPPORTED,
    CHECK_LOSS_IN_TERM,
    CHECK_PHOTOS_MATCH,
    CHECK_POLICY_MATCH,
    run_rule_checks,
)

GOOD = {
    "fnol.policy_number": "HO3-1000001",
    "declarations.policy_number": "ho3 1000001",
    "fnol.date_of_loss": "2026-02-15",
    "fnol.reported_date": "2026-02-16",
    "fnol.affected_rooms": ["Kitchen", "hallway"],
    "declarations.term_start": "2025-06-01",
    "declarations.term_end": "2026-06-01",
    "plumber_invoice.service_date": "2026-02-15",
    "plumber_invoice.total_amount": 800.0,
    "mitigation_invoice.start_date": "2026-02-16",
    "mitigation_invoice.total_amount": 2400.0,
    "adjuster_notes.inspection_date": "2026-02-18",
    "repair_estimate.line_items": [{"amount": 1000.0}, {"amount": 500.0}],
    "repair_estimate.subtotal": 1500.0,
    "repair_estimate.tax": 123.75,
    "repair_estimate.total_amount": 1623.75,
    "photo_1.room": "kitchen",
    "photo_2.room": "hallway",
}


def by_id(fields):
    return {r.check_id: r for r in run_rule_checks("CLM-1", fields)}


def test_consistent_claim_passes_all_six_in_order():
    results = run_rule_checks("CLM-1", GOOD)
    assert [r.check_id for r in results] == [
        CHECK_LOSS_IN_TERM,
        CHECK_POLICY_MATCH,
        CHECK_DATES_IN_ORDER,
        CHECK_ESTIMATE_ARITHMETIC,
        CHECK_ESTIMATE_SUPPORTED,
        CHECK_PHOTOS_MATCH,
    ]
    assert all(r.passed for r in results), {r.check_id: r.reason for r in results}


def test_loss_outside_term_is_flagged_with_reason_and_fields():
    check = by_id({**GOOD, "fnol.date_of_loss": "2026-07-01"})[CHECK_LOSS_IN_TERM]
    assert not check.passed and "outside" in check.reason
    assert "fnol.date_of_loss" in check.fields


def test_policy_number_mismatch_is_flagged():
    assert not by_id({**GOOD, "declarations.policy_number": "HO3-9"})[CHECK_POLICY_MATCH].passed


def test_dates_before_the_loss_or_missing_are_flagged():
    early = by_id({**GOOD, "mitigation_invoice.start_date": "2026-02-10"})[CHECK_DATES_IN_ORDER]
    assert not early.passed and "mitigation_invoice.start_date" in early.reason
    missing = dict(GOOD)
    del missing["adjuster_notes.inspection_date"]
    assert "missing" in by_id(missing)[CHECK_DATES_IN_ORDER].reason


def test_estimate_arithmetic():
    off = by_id(
        {**GOOD, "repair_estimate.subtotal": 1550.0, "repair_estimate.total_amount": 1673.75}
    )
    assert "line items sum to 1500.00" in off[CHECK_ESTIMATE_ARITHMETIC].reason
    bad_total = by_id({**GOOD, "repair_estimate.total_amount": 1700.0})
    assert not bad_total[CHECK_ESTIMATE_ARITHMETIC].passed
    within_tolerance = by_id({**GOOD, "repair_estimate.total_amount": 1624.5})
    assert within_tolerance[CHECK_ESTIMATE_ARITHMETIC].passed
    no_items = by_id({**GOOD, "repair_estimate.line_items": []})
    assert not no_items[CHECK_ESTIMATE_ARITHMETIC].passed


def test_inflated_estimate_is_flagged_with_the_ratio():
    inflated = by_id({**GOOD, "repair_estimate.total_amount": 10_000.0})[CHECK_ESTIMATE_SUPPORTED]
    assert not inflated.passed and "3.1x" in inflated.reason
    assert by_id({**GOOD, "repair_estimate.total_amount": 6_000.0})[CHECK_ESTIMATE_SUPPORTED].passed


def test_photo_rooms_must_be_fnol_rooms():
    wrong = by_id({**GOOD, "photo_2.room": "basement"})[CHECK_PHOTOS_MATCH]
    assert not wrong.passed and "photo_2" in wrong.reason
    unknown = by_id({**GOOD, "photo_1.room": None})[CHECK_PHOTOS_MATCH]
    assert not unknown.passed
    no_photos = {k: v for k, v in GOOD.items() if not k.startswith("photo_")}
    assert by_id(no_photos)[CHECK_PHOTOS_MATCH].passed


def test_missing_inputs_flag_instead_of_passing():
    results = by_id({})
    for check_id in (
        CHECK_LOSS_IN_TERM,
        CHECK_POLICY_MATCH,
        CHECK_DATES_IN_ORDER,
        CHECK_ESTIMATE_ARITHMETIC,
        CHECK_ESTIMATE_SUPPORTED,
    ):
        assert not results[check_id].passed
    assert "missing" in results[CHECK_LOSS_IN_TERM].reason
