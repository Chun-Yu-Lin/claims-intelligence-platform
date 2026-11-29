"""Figures for the walkthrough page (Phase 5 spec §5), written to docs/site/numbers.json.

Each figure carries its kind (measured, assumed or derived) and a source: a link to the committed
report for measured and derived figures, the assumption note for assumed ones. The page reads
every number from this file, and the eval gate fails if it is not regenerated.
"""

import argparse
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

REPORTS_URL = "https://github.com/Chun-Yu-Lin/claims-intelligence-platform/blob/main/evals/reports/"
ASSUMPTIONS_URL = (
    "https://github.com/Chun-Yu-Lin/claims-intelligence-platform/blob/main/evals/business_case.yaml"
)


def pct(x: float) -> str:
    text = f"{x * 100:.1f}".removesuffix(".0")
    return f"{text}%"


def usd(x: float) -> str:
    if abs(x) >= 1_000_000:
        return f"${x / 1_000_000:.2f}".rstrip("0").rstrip(".") + "M"
    if abs(x) >= 10_000:
        return f"${x / 1_000:.0f}k"
    if abs(x) >= 100:
        return f"${x:,.0f}"
    if abs(x) >= 1:
        return f"${x:.2f}"
    return f"${x:.4f}"


VENDORS = {"gemini": "Gemini", "claude": "Claude", "gpt": "OpenAI"}


def vendors(name: str) -> str:
    """'claude-haiku-5-5+gpt-6-luna' -> 'Claude and OpenAI'."""
    names = [VENDORS.get(m.split("-")[0], m) for m in name.split("+")]
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def whole_usd(x: float) -> str:
    return f"${x:,.0f}" if abs(x) < 10_000 else usd(x)


def count(x: float) -> str:
    return f"{x:,.0f}"


def _load(root: Path, name: str) -> dict[str, Any]:
    path = root / f"{name}.json"
    if not path.exists():
        raise KeyError(f"missing report {name}")
    return json.loads(path.read_text())


def build(reports_root: Path) -> dict[str, dict[str, Any]]:
    ext = _load(reports_root, "phase2b-extraction-test")
    cal = _load(reports_root, "phase2b-calibration-test")
    ret = _load(reports_root, "phase3-retrieval")
    agent = _load(reports_root, "phase3-agent-test")
    voters = _load(reports_root, "phase5-voter-sets-test")
    case = _load(reports_root, "phase5-business-case")
    out: dict[str, dict[str, Any]] = {}

    def add(key: str, value: Any, fmt: Callable[[Any], str], kind: str, source: str) -> None:
        out[key] = {"value": value, "display": fmt(value), "kind": kind, "source": source}

    def measured(key: str, report: str, value: float, fmt: Callable[[Any], str]) -> None:
        add(key, value, fmt, "measured", f"{REPORTS_URL}{report}.md")

    def derived(key: str, value: Any, fmt: Callable[[Any], str]) -> None:
        add(key, value, fmt, "derived", f"{REPORTS_URL}phase5-business-case.md")

    crit = ext["critical"]
    measured("n_test_claims", "phase2b-extraction-test", ext["n_claims"], count)
    measured("extraction_accuracy_clean", "phase2b-extraction-test", crit["clean"]["accuracy"], pct)
    measured("extraction_accuracy_messy", "phase2b-extraction-test", crit["messy"]["accuracy"], pct)
    measured("extraction_cost_per_claim", "phase2b-extraction-test", ext["cost_per_claim_usd"], usd)
    measured("ece", "phase2b-calibration-test", round(cal["ece"], 4), lambda x: f"{x:.3f}")
    measured("recall_at_5", "phase3-retrieval", ret["recall"], pct)
    for key in ("citation_accuracy", "route_accuracy", "auto_route_share", "wrong_auto_routes"):
        measured(key, "phase3-agent-test", agent[key], pct)
    measured("auto_route_ceiling", "phase3-agent-test", agent["auto_route_ceiling"], pct)
    measured(
        "agent_cost_per_claim",
        "phase3-agent-test",
        round(agent["agent_cost_per_claim_usd"], 4),
        usd,
    )
    measured("review_share", "phase3-agent-test", round(1 - agent["auto_route_share"], 4), pct)

    sets = voters["sets"]
    three = max(sets, key=lambda s: len(s["models"]))
    safe = min(
        (s for s in sets if s["wrong_at_full_agreement"] == 0),
        key=lambda s: (s["cost_per_claim_usd"], s["name"]),
    )
    singles = [s for s in sets if len(s["models"]) == 1]
    vs = "phase5-voter-sets-test"
    measured("voters_three_cost", vs, three["cost_per_claim_usd"], usd)
    measured("voters_three_wrong_full", vs, three["wrong_at_full_agreement"], count)
    measured("voters_cheapest_safe_cost", vs, safe["cost_per_claim_usd"], usd)
    add("voters_cheapest_safe_name", safe["name"], vendors, "measured", f"{REPORTS_URL}{vs}.md")
    measured(
        "voters_single_wrong_full_min",
        vs,
        min(s["wrong_at_full_agreement"] for s in singles),
        count,
    )

    for key, a in case["assumptions"].items():
        fmt = whole_usd if key.endswith("_usd") else count
        add(f"assume_{key}", a["value"], fmt, "assumed", a["note"])

    y = case["annual"]
    derived(
        "model_cost_per_claim",
        round(y["model_cost_usd"] / case["assumptions"]["claims_per_year"]["value"], 4),
        usd,
    )
    derived("manual_cost_year", y["manual_cost_usd"], usd)
    derived("automated_cost_year", y["automated_cost_usd"], usd)
    derived("reviewer_cost_year", y["reviewer_cost_usd"], usd)
    derived("model_cost_year", y["model_cost_usd"], usd)
    derived("platform_cost_year", y["platform_cost_usd"], usd)
    derived("net_saving_year", y["net_saving_usd"], usd)
    derived("hours_saved_year", y["adjuster_hours_saved"], count)
    derived("reviewer_minutes_per_claim", y["reviewer_minutes_per_claim"], lambda x: f"{x:.1f}")
    derived("cost_per_claim_manual", y["cost_per_claim_manual_usd"], usd)
    derived("cost_per_claim_automated", y["cost_per_claim_automated_usd"], usd)
    derived(
        "triage_cost_reduction",
        round(1 - y["cost_per_claim_automated_usd"] / y["cost_per_claim_manual_usd"], 4),
        lambda x: f"{x:.0%}",
    )
    derived("payback_months", y["payback_months"], lambda x: "none" if x is None else f"{x:.1f}")
    target = next(
        s
        for s in case["sensitivity"]
        if s["auto_route"] == "target"
        and s["assisted_minutes"] == case["assumptions"]["assisted_minutes_per_claim"]["value"]
    )
    derived("net_saving_year_at_target", target["net_saving_usd"], usd)
    return dict(sorted(out.items()))


def main() -> None:
    parser = argparse.ArgumentParser(description="Write the walkthrough page's figures")
    parser.add_argument("--reports-root", type=Path, default=Path("evals/reports"))
    parser.add_argument("--out", type=Path, default=Path("docs/site/numbers.json"))
    args = parser.parse_args()
    numbers = build(args.reports_root)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(numbers, indent=2) + "\n")
    print(f"wrote {len(numbers)} figures to {args.out}")
