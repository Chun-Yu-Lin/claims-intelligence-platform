import re

from claims_core.trust.agreement import majority, normalise
from claims_evals.routing import build, mark_frontier, score_set, to_markdown, voter_sets


def r(gold, votes, messy=False, claim="A"):
    value, agreement = majority(list(votes.values()), planned=len(votes))
    return {
        "claim_id": claim,
        "gold": gold,
        "votes": votes,
        "failed": [],
        "critical": True,
        "messy": messy,
        "predicted": value,
        "agreement": agreement,
        "correct": normalise(value) == normalise(gold),
    }


def run(claim, model, cost, latency=100):
    return {
        "claim_id": claim,
        "doc_key": "fnol",
        "model": model,
        "cost_usd": cost,
        "latency_ms": latency,
        "failed": False,
    }


ROWS = [r(1, {"g": 2, "c": 1, "o": 1}), r(1, {"g": 1, "c": 1, "o": 1}, messy=True)]


def test_voter_sets_are_all_subsets_in_plan_order():
    assert voter_sets(["g", "c", "o"]) == [
        ("g",),
        ("c",),
        ("o",),
        ("g", "c"),
        ("g", "o"),
        ("c", "o"),
        ("g", "c", "o"),
    ]


def test_single_model_wrong_at_full_agreement_equals_its_errors():
    runs = [run("A", "g", 0.01), run("A", "c", 0.02), run("A", "o", 0.03)]
    s = score_set(ROWS, runs, ("g",))
    assert s["wrong_at_full_agreement"] == 1 and s["gate_pass_share"] == 1.0
    assert s["accuracy_clean"] == 0.0 and s["accuracy_messy"] == 1.0
    assert s["ece"] is None and s["cost_per_claim_usd"] == 0.01


def test_three_way_vote_catches_the_lone_error():
    runs = [run("A", m, 0.01) for m in "gco"] + [run("B", m, 0.03) for m in "gco"]
    s = score_set(ROWS, runs, ("g", "c", "o"))
    assert s["wrong_at_full_agreement"] == 0 and s["gate_pass_share"] == 0.5
    assert s["accuracy"] == 1.0
    assert s["cost_per_claim_usd"] == 0.06  # (0.03 + 0.09) over 2 claims
    assert s["latency_ms_per_claim"] == 300


def test_frontier_drops_dominated_sets():
    sets = [
        {"name": "a", "cost_per_claim_usd": 0.01, "wrong_at_full_agreement": 5},
        {"name": "b", "cost_per_claim_usd": 0.02, "wrong_at_full_agreement": 5},
        {"name": "c", "cost_per_claim_usd": 0.03, "wrong_at_full_agreement": 0},
    ]
    assert [s["frontier"] for s in mark_frontier(sets)] == [True, False, True]


def test_report_is_sorted_by_cost_and_renders():
    runs = [run("A", "g", 0.01), run("A", "c", 0.02), run("A", "o", 0.03)]
    report = build(ROWS, runs, ["g", "c", "o"])
    costs = [s["cost_per_claim_usd"] for s in report["sets"]]
    assert costs == sorted(costs) and len(costs) == 7
    assert report["n_claims"] == 1 and report["n_fields"] == 2
    md = to_markdown(report)
    assert "| g+c+o |" in md
    assert re.search(r"\d{4}-\d{2}-\d{2}", md) is None
