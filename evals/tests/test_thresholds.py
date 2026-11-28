import pytest

from claims_core.trust.schemas import GATE_CRITICAL_KEYS
from claims_evals.thresholds import ClaimInputs, choose_agreement, sweep_agreement, sweep_ratio


def claim(
    cid,
    gold=("FAST_TRACK", "COVERED"),
    weak=None,
    agreement=2 / 3,
    route="FAST_TRACK",
    scenario="burst_pipe",
    estimate=1000.0,
    evidence=1000.0,
):
    fields = {k: ("x", 1.0) for k in GATE_CRITICAL_KEYS}
    fields["repair_estimate.total_amount"] = (estimate, 1.0)
    fields["mitigation_invoice.total_amount"] = (evidence / 2, 1.0)
    fields["plumber_invoice.total_amount"] = (evidence / 2, 1.0)
    if weak:
        fields[weak] = (fields[weak][0], agreement)
    return ClaimInputs(
        claim_id=cid,
        scenario=scenario,
        gold_route=gold[0],
        gold_coverage=gold[1],
        fields=fields,
        flagged=[],
        route=route,
        coverage="COVERED",
    )


def test_lower_agreement_routes_more_but_may_route_wrongly():
    claims = [
        claim("A"),
        claim("B", weak="fnol.policy_number"),  # right, at 2/3
        claim("C", weak="fnol.policy_number", gold=("DESK", "NOT_COVERED")),  # wrong if routed
    ]
    table = {round(r["min_agreement"], 4): r for r in sweep_agreement(claims, [1.0, 2 / 3])}
    assert table[1.0]["auto_route_share"] == pytest.approx(1 / 3)
    assert table[1.0]["wrong_auto_routes"] == 0.0
    assert table[round(2 / 3, 4)]["auto_route_share"] == pytest.approx(1.0)
    assert table[round(2 / 3, 4)]["wrong_auto_routes"] == pytest.approx(1 / 3)
    assert choose_agreement(list(table.values()))["min_agreement"] == 1.0


def test_escalated_claims_never_go_straight_through():
    table = sweep_agreement([claim("A", route=None)], [1.0])
    assert table[0]["straight_through"] == 0


def test_choose_prefers_more_auto_routing_and_returns_none_when_nothing_qualifies():
    rows = [
        {"min_agreement": 1.0, "auto_route_share": 0.3, "wrong_auto_routes": 0.0},
        {"min_agreement": 2 / 3, "auto_route_share": 0.4, "wrong_auto_routes": 0.0},
    ]
    assert choose_agreement(rows)["min_agreement"] == 2 / 3
    bad = [{"min_agreement": 1.0, "auto_route_share": 0.5, "wrong_auto_routes": 0.1}]
    assert choose_agreement(bad) is None


def test_ratio_sweep_picks_the_midpoint_of_the_gap():
    claims = [
        claim("A", estimate=1000, evidence=1000),
        claim("B", estimate=1500, evidence=1000),
        claim("C", estimate=3000, evidence=1000, scenario="inflated_estimate"),
    ]
    out = sweep_ratio(claims)
    assert out["separable"] is True
    assert (out["max_other"], out["min_inflated"]) == (1.5, 3.0)
    assert out["chosen"] == 2.2  # midpoint 2.25, rounded down to one decimal
