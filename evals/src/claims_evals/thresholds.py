"""Dev-only threshold sweep (Phase 2b spec §4.4): the agreement gate and the estimate ratio.

max_amount is not swept: the generator defines gold FAST_TRACK by the 10,000 USD limit, so
tuning it against gold would only recover that number.
"""

import argparse
import json
import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from claims_core.domain.enums import CoveragePosition, Route
from claims_core.domain.models import AgentRecommendation, CheckResult, ExtractedField
from claims_gateway.gates import GateConfig, evaluate_gates, is_straight_through

WRONG_AUTO_ROUTE_TARGET = 0.02  # domain spec §1.4
SWEEP_AGENT_VERSION = "agent-v3"  # the dev agent run the Phase 2b sweep chose the gate from
ESTIMATE_KEY = "repair_estimate.total_amount"
EVIDENCE_KEYS = ("mitigation_invoice.total_amount", "plumber_invoice.total_amount")


@dataclass(frozen=True)
class ClaimInputs:
    claim_id: str
    scenario: str
    gold_route: str
    gold_coverage: str
    fields: dict[str, tuple[Any, float]]  # field key -> (value, agreement)
    flagged: list[str]
    route: str | None  # None: the agent escalated without a recommendation
    coverage: str | None


def _straight(c: ClaimInputs, config: GateConfig) -> bool:
    if c.route is None:
        return False
    rec = AgentRecommendation(
        claim_id=c.claim_id,
        route=Route(c.route),
        coverage_position=CoveragePosition(c.coverage),
        cited_clauses=("sweep",),  # the gates read route and coverage only
        rationale="sweep",
        model="sweep",
        prompt_version="sweep",
    )
    fields = {
        k: ExtractedField(
            claim_id=c.claim_id, field_name=k, value=v, agreement=a, created_by="system:eval"
        )
        for k, (v, a) in c.fields.items()
    }
    checks = [
        CheckResult(claim_id=c.claim_id, check_id=x, passed=False, reason="flagged")
        for x in c.flagged
    ]
    return is_straight_through(evaluate_gates(rec, fields, checks, config))


def sweep_agreement(claims: Sequence[ClaimInputs], levels: Sequence[float]) -> list[dict]:
    table = []
    for level in levels:
        straight = [c for c in claims if _straight(c, GateConfig(min_agreement=level))]
        wrong = [
            c for c in straight if c.gold_route != "FAST_TRACK" or c.gold_coverage != "COVERED"
        ]
        table.append(
            {
                "min_agreement": level,
                "auto_route_share": len(straight) / len(claims),
                "wrong_auto_routes": len(wrong) / len(straight) if straight else 0.0,
                "straight_through": len(straight),
                "wrong": len(wrong),
            }
        )
    return table


def choose_agreement(table: Sequence[dict]) -> dict | None:
    ok = [r for r in table if r["wrong_auto_routes"] <= WRONG_AUTO_ROUTE_TARGET]
    # Highest auto-route share; a tie goes to the stricter threshold.
    return max(ok, key=lambda r: (r["auto_route_share"], r["min_agreement"])) if ok else None


def _ratio(c: ClaimInputs) -> float | None:
    estimate = c.fields.get(ESTIMATE_KEY, (None, 0.0))[0]
    evidence = [c.fields.get(k, (None, 0.0))[0] for k in EVIDENCE_KEYS]
    numbers = [estimate, *evidence]
    if any(not isinstance(v, int | float) or isinstance(v, bool) for v in numbers):
        return None
    total = sum(evidence)
    return estimate / total if total else None


def sweep_ratio(claims: Sequence[ClaimInputs]) -> dict:
    groups: dict[bool, list[float]] = defaultdict(list)
    for c in claims:
        r = _ratio(c)
        if r is not None:
            groups[c.scenario == "inflated_estimate"].append(r)
    max_other, min_inflated = max(groups[False]), min(groups[True])
    separable = max_other < min_inflated
    chosen = math.floor((max_other + min_inflated) / 2 * 10) / 10 if separable else None
    return {
        "separable": separable,
        "max_other": round(max_other, 2),
        "min_inflated": round(min_inflated, 2),
        "chosen": chosen,
        "unscored_claims": len(claims) - sum(len(v) for v in groups.values()),
    }


def load_dev_inputs(
    results_root: Path, prompt_version: str, agent_version: str
) -> list[ClaimInputs]:
    from claims_evals.extraction import ENSEMBLE

    base = results_root / "dev" / ENSEMBLE / prompt_version
    fields: dict[str, dict[str, tuple[Any, float]]] = defaultdict(dict)
    for line in (base / "fields.jsonl").read_text().splitlines():
        r = json.loads(line)
        fields[r["claim_id"]][f"{r['doc_key']}.{r['field']}"] = (r["predicted"], r["agreement"])
    flagged: dict[str, list[str]] = defaultdict(list)
    for line in (base / "checks.jsonl").read_text().splitlines():
        r = json.loads(line)
        if r["actual_flag"]:
            flagged[r["claim_id"]].append(r["check_id"])
    runs = results_root / "agent" / "dev" / agent_version / "runs.jsonl"
    out = []
    for line in runs.read_text().splitlines():
        r = json.loads(line)
        if r["run"] != 1:
            continue
        out.append(
            ClaimInputs(
                claim_id=r["claim_id"],
                scenario=r["scenario"],
                gold_route=r["gold_route"],
                gold_coverage=r["gold_coverage"],
                fields=fields[r["claim_id"]],
                flagged=flagged[r["claim_id"]],
                route=r["route"],
                coverage=r["coverage"],
            )
        )
    return out


def to_markdown(table: Sequence[dict], chosen: dict | None, ratio: dict) -> str:
    lines = [
        "# Phase 2b threshold sweep (dev split)",
        "",
        "Gates recomputed offline from the recorded dev extraction, rule checks and agent run.",
        f"Selection rule: the highest auto-route share with wrong auto-routes ≤ "
        f"{WRONG_AUTO_ROUTE_TARGET:.0%}; a tie goes to the stricter threshold.",
        "",
        "## Agreement gate",
        "",
        "| min_agreement | Auto-route share | Straight-through | Wrong auto-routes |",
        "|---|---|---|---|",
        *[
            f"| {r['min_agreement']:.4g} | {r['auto_route_share']:.1%} | "
            f"{r['straight_through']} | {r['wrong']} ({r['wrong_auto_routes']:.1%}) |"
            for r in table
        ],
        "",
        f"**Chosen:** {chosen['min_agreement']:.4g}"
        if chosen
        else "**No level meets the wrong-auto-route target; keeping 1.0.**",
        "",
        "## Estimate-support ratio",
        "",
        "Repair estimate total ÷ (mitigation total + plumber total), from extracted values.",
        "",
        f"- Highest ratio among other scenarios: {ratio['max_other']}",
        f"- Lowest ratio among inflated estimates: {ratio['min_inflated']}",
        f"- Claims without all three amounts: {ratio['unscored_claims']}",
        f"- **Chosen:** {ratio['chosen']} (midpoint of the gap, rounded down)"
        if ratio["separable"]
        else "- **Not separable on dev; keeping 2.0**",
        "",
        "## Amount limit",
        "",
        "Not swept. Gold FAST_TRACK is defined by the 10,000 USD limit, so it stays a business "
        "rule.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    from claims_core.trust.prompts import PROMPT_VERSION

    parser = argparse.ArgumentParser(description="Dev-only threshold sweep")
    parser.add_argument("--results-root", type=Path, default=Path("evals/results"))
    parser.add_argument("--reports-root", type=Path, default=Path("evals/reports"))
    args = parser.parse_args()
    claims = load_dev_inputs(args.results_root, PROMPT_VERSION, SWEEP_AGENT_VERSION)
    table = sweep_agreement(claims, [1.0, 2 / 3])
    chosen = choose_agreement(table)
    ratio = sweep_ratio(claims)
    stem = args.reports_root / "phase2b-thresholds-dev"
    stem.with_suffix(".json").write_text(
        json.dumps({"agreement": table, "chosen": chosen, "ratio": ratio}, indent=2)
    )
    stem.with_suffix(".md").write_text(to_markdown(table, chosen, ratio))
    print(to_markdown(table, chosen, ratio))
