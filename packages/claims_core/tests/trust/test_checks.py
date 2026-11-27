from claims_core.trust.checks import CHECK_LOSS_IN_TERM, CHECK_POLICY_MATCH, run_rule_checks

GOOD = {
    "fnol.policy_number": "HO3-1000001",
    "declarations.policy_number": "ho3 1000001",
    "fnol.date_of_loss": "2026-02-15",
    "declarations.term_start": "2025-06-01",
    "declarations.term_end": "2026-06-01",
}


def by_id(results):
    return {r.check_id: r for r in results}


def test_consistent_claim_passes_both_checks():
    results = by_id(run_rule_checks("CLM-1", GOOD))
    assert results[CHECK_LOSS_IN_TERM].passed and results[CHECK_POLICY_MATCH].passed


def test_loss_outside_term_is_flagged_with_reason_and_fields():
    results = by_id(run_rule_checks("CLM-1", {**GOOD, "fnol.date_of_loss": "2026-07-01"}))
    check = results[CHECK_LOSS_IN_TERM]
    assert not check.passed
    assert "outside" in check.reason
    assert "fnol.date_of_loss" in check.fields


def test_policy_number_mismatch_is_flagged():
    results = by_id(run_rule_checks("CLM-1", {**GOOD, "declarations.policy_number": "HO3-9"}))
    assert not results[CHECK_POLICY_MATCH].passed


def test_missing_inputs_flag_instead_of_passing():
    results = by_id(run_rule_checks("CLM-1", {}))
    assert not results[CHECK_LOSS_IN_TERM].passed
    assert "missing" in results[CHECK_LOSS_IN_TERM].reason
    assert not results[CHECK_POLICY_MATCH].passed
