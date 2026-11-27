from claims_core.domain.enums import CoveragePosition, Route
from claims_core.domain.models import AgentRecommendation, CheckResult, ExtractedField
from claims_core.trust.schemas import ALL_CRITICAL_KEYS
from claims_gateway.gates import GateConfig, evaluate_gates, is_straight_through


def fields(agreement=1.0, amount=1800.0, **overrides):
    values = {k: "x" for k in ALL_CRITICAL_KEYS}
    values["plumber_invoice.total_amount"] = amount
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
    assert names_failed(results) == []
    assert is_straight_through(results)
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
    assert names_failed(evaluate_gates(rec(), fields(amount=10_000.01), CHECKS_OK, cfg)) == [
        "amount_under_threshold"
    ]


def test_missing_or_null_critical_field_blocks():
    f = fields()
    del f["fnol.date_of_loss"]
    assert "critical_fields_confident" in names_failed(
        evaluate_gates(rec(), f, CHECKS_OK, GateConfig())
    )
    f = fields(**{"plumber_invoice.cause_category": None})
    assert "critical_fields_confident" in names_failed(
        evaluate_gates(rec(), f, CHECKS_OK, GateConfig())
    )


def test_risk_gate_enabled_without_a_score_blocks():
    results = evaluate_gates(rec(), fields(), CHECKS_OK, GateConfig(risk_gate_enabled=True))
    assert names_failed(results) == ["risk_score_below_threshold"]
