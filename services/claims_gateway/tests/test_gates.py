from claims_core.domain.enums import CoveragePosition, Route
from claims_core.domain.models import AgentRecommendation, CheckResult, ExtractedField
from claims_core.trust.schemas import GATE_CRITICAL_KEYS
from claims_gateway.gates import GateConfig, claimed_amount, evaluate_gates, is_straight_through


def fields(agreement=1.0, claimed=1800.0, **overrides):
    values = {k: "x" for k in GATE_CRITICAL_KEYS}
    values.update(
        {
            "mitigation_invoice.total_amount": claimed / 2,
            "plumber_invoice.total_amount": claimed / 4,
            "repair_estimate.total_amount": claimed / 4,
        }
    )
    values.update(overrides)
    return {
        k: ExtractedField(
            claim_id="C", field_name=k, value=v, agreement=agreement, created_by="system:test"
        )
        for k, v in values.items()
    }


def rec(route=Route.FAST_TRACK, coverage=CoveragePosition.COVERED):
    return AgentRecommendation(
        claim_id="C",
        route=route,
        coverage_position=coverage,
        cited_clauses=("SEC1-COV-A",),
        rationale="r",
        model="m",
        prompt_version="p",
    )


CHECKS_OK = [CheckResult(claim_id="C", check_id="rule.a", passed=True, reason="ok")]


def names_failed(results):
    return [r.name for r in results if not r.passed]


def test_clean_covered_fast_track_claim_goes_straight_through():
    results = evaluate_gates(rec(), fields(), CHECKS_OK, GateConfig())
    assert names_failed(results) == [] and is_straight_through(results)
    risk = next(r for r in results if r.name == "risk_score_below_threshold")
    assert "disabled" in risk.detail


def test_each_gate_can_block():
    cfg = GateConfig()
    assert names_failed(evaluate_gates(rec(), fields(agreement=2 / 3), CHECKS_OK, cfg)) == [
        "critical_fields_confident"
    ]
    flagged = [CheckResult(claim_id="C", check_id="rule.a", passed=False, reason="bad")]
    assert names_failed(evaluate_gates(rec(), fields(), flagged, cfg)) == ["no_check_flags"]
    assert "coverage_covered" in names_failed(
        evaluate_gates(rec(coverage=CoveragePosition.NOT_COVERED), fields(), CHECKS_OK, cfg)
    )
    assert names_failed(evaluate_gates(rec(route=Route.DESK), fields(), CHECKS_OK, cfg)) == [
        "route_fast_track"
    ]
    assert names_failed(evaluate_gates(rec(), fields(claimed=10_000.01), CHECKS_OK, cfg)) == [
        "amount_under_threshold"
    ]


def test_amount_is_the_sum_of_the_three_documents():
    f = fields(claimed=9_000.0, **{"repair_estimate.total_amount": 4_250.0})
    assert claimed_amount(f) == 11_000.0
    assert "amount_under_threshold" in names_failed(
        evaluate_gates(rec(), f, CHECKS_OK, GateConfig())
    )


def test_missing_critical_field_or_amount_component_blocks():
    f = fields()
    del f["fnol.date_of_loss"]
    assert "critical_fields_confident" in names_failed(
        evaluate_gates(rec(), f, CHECKS_OK, GateConfig())
    )
    f = fields()
    del f["repair_estimate.total_amount"]
    assert claimed_amount(f) is None
    failed = names_failed(evaluate_gates(rec(), f, CHECKS_OK, GateConfig()))
    assert {"critical_fields_confident", "amount_under_threshold"} <= set(failed)
    f = fields(**{"plumber_invoice.cause_category": None})
    assert "critical_fields_confident" in names_failed(
        evaluate_gates(rec(), f, CHECKS_OK, GateConfig())
    )


def test_null_water_backup_sublimit_does_not_block():
    f = fields(**{"declarations.water_backup_sublimit": None})
    assert is_straight_through(evaluate_gates(rec(), f, CHECKS_OK, GateConfig()))


def test_risk_gate_enabled_without_a_score_blocks():
    results = evaluate_gates(rec(), fields(), CHECKS_OK, GateConfig(risk_gate_enabled=True))
    assert names_failed(results) == ["risk_score_below_threshold"]


def test_confident_null_on_a_nullable_key_passes():
    f = fields(**{"declarations.water_backup_sublimit": None})
    assert names_failed(evaluate_gates(rec(), f, CHECKS_OK, GateConfig())) == []


def test_null_on_a_required_key_blocks_even_when_agreed():
    results = evaluate_gates(rec(), fields(**{"fnol.date_of_loss": None}), CHECKS_OK, GateConfig())
    gate = next(r for r in results if r.name == "critical_fields_confident")
    assert not gate.passed and "fnol.date_of_loss" in gate.detail


def test_weakly_agreed_null_on_a_nullable_key_blocks():
    f = fields(**{"plumber_invoice.leak_duration_days": None})
    key = "plumber_invoice.leak_duration_days"
    f[key] = f[key].model_copy(update={"agreement": 2 / 3})
    assert names_failed(evaluate_gates(rec(), f, CHECKS_OK, GateConfig())) == [
        "critical_fields_confident"
    ]


def test_two_thirds_threshold_accepts_two_of_three_exactly():
    results = evaluate_gates(
        rec(), fields(agreement=2 / 3), CHECKS_OK, GateConfig(min_agreement=2 / 3)
    )
    assert names_failed(results) == []
