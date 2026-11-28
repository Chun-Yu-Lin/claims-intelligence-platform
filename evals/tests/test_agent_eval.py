import re

import pytest

from claims_evals.agent import AgentRow, score, to_markdown


def row(
    claim,
    run,
    route,
    cov,
    straight,
    gold=("FAST_TRACK", "COVERED"),
    accepted=None,
    recorded=True,
    scenario="burst_pipe",
    cited=(),
    gold_clauses=(),
):
    routes, covs = accepted or ([gold[0]], [gold[1]])
    return AgentRow(
        claim_id=claim,
        split="test",
        scenario=scenario,
        run=run,
        recorded=recorded,
        route=route,
        coverage=cov,
        cited_clauses=list(cited),
        straight_through=straight,
        status="CLOSED_TRIAGE" if straight else "IN_REVIEW",
        gold_route=gold[0],
        gold_coverage=gold[1],
        accepted_routes=routes,
        accepted_coverages=covs,
        input_tokens=1000,
        output_tokens=100,
        gold_clauses=list(gold_clauses),
    )


def test_single_run_metrics():
    rows = [
        row("A", 1, "FAST_TRACK", "COVERED", True),
        row("B", 1, "DESK", "COVERED", False),  # wrong route
        row(
            "C",
            1,
            "DESK",
            "NEEDS_INFO",
            False,
            accepted=(["DESK", "FAST_TRACK"], ["COVERED", "NEEDS_INFO"]),
        ),  # an accepted escalation
        row(
            "D", 1, "FAST_TRACK", "COVERED", True, gold=("DESK", "NOT_COVERED")
        ),  # wrong auto-route
        row("E", 1, None, None, False, recorded=False),  # escalated, no recommendation
    ]
    rep = score(rows)
    assert rep["route_accuracy"] == pytest.approx(2 / 5)  # A, C
    assert rep["coverage_accuracy"] == pytest.approx(3 / 5)  # A, B, C
    assert rep["auto_route_share"] == pytest.approx(2 / 5)
    assert rep["wrong_auto_routes"] == pytest.approx(1 / 2)
    assert rep["escalations"] == 1
    assert rep["auto_route_ceiling"] == pytest.approx(4 / 5)  # gold FAST_TRACK share
    assert rep["auto_route_recall"] == pytest.approx(1 / 4)  # A of A, B, C, E


def test_consistency_and_majority_agreement_over_runs():
    rows = [row("A", i, "FAST_TRACK", "COVERED", True) for i in range(1, 6)]
    rows += [row("B", i, "DESK" if i <= 3 else "FAST_TRACK", "COVERED", False) for i in range(1, 6)]
    rep = score(rows)
    assert rep["runs"] == 5
    assert rep["consistency"] == pytest.approx(1 / 2)  # A identical, B not
    assert rep["majority_agreement"] == pytest.approx(1 / 2)  # B's majority DESK isn't accepted


def test_cost_per_claim_run_uses_the_given_prices():
    rep = score([row("A", 1, "FAST_TRACK", "COVERED", True)], input_usd=0.75, output_usd=3.75)
    assert rep["agent_cost_per_claim_usd"] == pytest.approx((1000 * 0.75 + 100 * 3.75) / 1e6)


def test_markdown_shows_consistency_only_with_repeated_runs():
    gate = {"min_agreement": 1.0, "max_amount": 10_000.0}
    one = to_markdown(
        score([row("A", 1, "FAST_TRACK", "COVERED", True)]),
        split="dev",
        gate=gate,
        title="Phase 3",
        prompt_version="agent-v4",
    )
    assert "Identical across runs" not in one
    many = [row("A", i, "FAST_TRACK", "COVERED", True) for i in (1, 2)]
    md = to_markdown(
        score(many), split="test", gate=gate, title="Phase 3", prompt_version="agent-v4"
    )
    assert "Identical across runs" in md and "| ≥95% |" in md
    assert re.search(r"\d{4}-\d{2}-\d{2}", md) is None


def test_citation_accuracy_needs_every_gold_clause_and_counts_extras():
    rows = [
        row("A", 1, "FAST_TRACK", "COVERED", True, cited=["X", "Y"], gold_clauses=["X", "Y"]),
        row("B", 1, "FAST_TRACK", "COVERED", True, cited=["X"], gold_clauses=["X", "Y"]),
        row("C", 1, "FAST_TRACK", "COVERED", True, cited=["X", "Z"], gold_clauses=["X"]),
    ]
    rep = score(rows)
    assert rep["citation_accuracy"] == pytest.approx(2 / 3)  # A and C
    assert rep["extra_citations"] == pytest.approx(1 / 3)  # C
    md = to_markdown(
        rep,
        split="dev",
        gate={"min_agreement": 1.0, "max_amount": 1e4},
        title="Phase 3",
        prompt_version="agent-v4",
    )
    assert "| Citation accuracy (all gold clauses cited) | 66.7% | ≥90% |" in md


def test_rows_without_gold_clauses_report_no_citation_metric():
    rep = score([row("A", 1, "FAST_TRACK", "COVERED", True)])
    assert "citation_accuracy" not in rep
    md = to_markdown(
        rep,
        split="dev",
        gate={"min_agreement": 1.0, "max_amount": 1e4},
        title="Phase 2b",
        prompt_version="agent-v3",
    )
    assert "Citation accuracy" not in md and "# Phase 2b agent eval" in md
