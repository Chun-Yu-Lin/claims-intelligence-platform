"""Cost model and value summary (Phase 5 spec §3).

Every input is either measured (read from a committed eval report, with its source) or a stated
assumption from evals/business_case.yaml (with its note). Outputs are derived from those inputs.
"""

import argparse
import json
from pathlib import Path
from typing import Any

import yaml

MEASURED: dict[str, tuple[str, tuple[str, ...]]] = {
    "extraction_cost_per_claim_usd": ("phase2b-extraction-test", ("cost_per_claim_usd",)),
    "agent_cost_per_claim_usd": ("phase3-agent-test", ("agent_cost_per_claim_usd",)),
    "auto_route_share": ("phase3-agent-test", ("auto_route_share",)),
    "auto_route_ceiling": ("phase3-agent-test", ("auto_route_ceiling",)),
    "wrong_auto_routes": ("phase3-agent-test", ("wrong_auto_routes",)),
}
ASSUMPTIONS = (
    "claims_per_year",
    "manual_minutes_per_claim",
    "assisted_minutes_per_claim",
    "auto_route_minutes_per_claim",
    "adjuster_cost_per_hour_usd",
    "platform_cost_per_month_usd",
    "build_cost_usd",
)
TARGET_AUTO_ROUTE_SHARE = 0.5  # domain spec §1.4
ASSISTED_MINUTES_RANGE = (10, 20)


def load_measured(reports_root: Path) -> dict[str, dict[str, Any]]:
    out = {}
    for name, (report, path) in MEASURED.items():
        file = reports_root / f"{report}.json"
        if not file.exists():
            raise KeyError(f"missing report {report} (needed for {name})")
        data: Any = json.loads(file.read_text())
        for key in path:
            if key not in data:
                raise KeyError(f"{report} has no {'.'.join(path)} (needed for {name})")
            data = data[key]
        out[name] = {"value": float(data), "source": f"{report}.{'.'.join(path)}"}
    return out


def load_assumptions(path: Path) -> dict[str, dict[str, Any]]:
    raw = yaml.safe_load(path.read_text())
    missing = [k for k in ASSUMPTIONS if k not in raw]
    if missing:
        raise KeyError(f"{path} is missing {', '.join(missing)}")
    return {k: {"value": float(raw[k]["value"]), "note": str(raw[k]["note"])} for k in ASSUMPTIONS}


def annual(
    m: dict[str, float], a: dict[str, float], *, auto_share: float, assisted_minutes: float
) -> dict[str, float | None]:
    claims, rate = a["claims_per_year"], a["adjuster_cost_per_hour_usd"]
    manual = claims * a["manual_minutes_per_claim"] / 60 * rate
    model = claims * (m["extraction_cost_per_claim_usd"] + m["agent_cost_per_claim_usd"])
    platform = a["platform_cost_per_month_usd"] * 12
    reviewer_minutes = (
        auto_share * a["auto_route_minutes_per_claim"] + (1 - auto_share) * assisted_minutes
    )
    reviewer = claims * reviewer_minutes / 60 * rate
    automated = model + platform + reviewer
    net = manual - automated
    return {
        "manual_cost_usd": round(manual, 2),
        "model_cost_usd": round(model, 2),
        "platform_cost_usd": round(platform, 2),
        "reviewer_cost_usd": round(reviewer, 2),
        "automated_cost_usd": round(automated, 2),
        "net_saving_usd": round(net, 2),
        "adjuster_hours_saved": round(
            claims * (a["manual_minutes_per_claim"] - reviewer_minutes) / 60, 2
        ),
        "reviewer_minutes_per_claim": round(reviewer_minutes, 2),
        "cost_per_claim_manual_usd": round(manual / claims, 2),
        "cost_per_claim_automated_usd": round(automated / claims, 2),
        "payback_months": round(a["build_cost_usd"] / (net / 12), 2) if net > 0 else None,
    }


def build(measured: dict[str, dict[str, Any]], assumptions: dict[str, dict[str, Any]]) -> dict:
    m = {k: v["value"] for k, v in measured.items()}
    a = {k: v["value"] for k, v in assumptions.items()}
    shares = [
        ("measured", m["auto_route_share"]),
        ("dataset ceiling", m["auto_route_ceiling"]),
        ("target", TARGET_AUTO_ROUTE_SHARE),
    ]
    minutes = [
        ASSISTED_MINUTES_RANGE[0],
        a["assisted_minutes_per_claim"],
        ASSISTED_MINUTES_RANGE[1],
    ]
    sensitivity = []
    for label, share in shares:
        for mins in minutes:
            y = annual(m, a, auto_share=share, assisted_minutes=mins)
            sensitivity.append(
                {
                    "auto_route": label,
                    "auto_route_share": share,
                    "assisted_minutes": mins,
                    "net_saving_usd": y["net_saving_usd"],
                    "payback_months": y["payback_months"],
                }
            )
    return {
        "measured": measured,
        "assumptions": assumptions,
        "annual": annual(
            m, a, auto_share=m["auto_route_share"], assisted_minutes=a["assisted_minutes_per_claim"]
        ),
        "sensitivity": sensitivity,
    }


def _usd(x: float | None) -> str:
    return "n/a" if x is None else f"${x:,.0f}"


def _months(x: float | None) -> str:
    return "no payback" if x is None else f"{x:.1f} months"


def to_markdown(report: dict[str, Any]) -> str:
    y = report["annual"]
    lines = [
        "# Phase 5 business case",
        "",
        "Every input is either measured (from a committed eval report) or a stated assumption "
        "(from `evals/business_case.yaml`). Everything else is derived from them.",
        "",
        "## Measured inputs",
        "",
        "| Input | Value | Source |",
        "|---|---|---|",
    ]
    lines += [
        f"| {k} | {v['value']:.4g} | `{v['source']}` |" for k, v in report["measured"].items()
    ]
    lines += ["", "## Assumptions", "", "| Assumption | Value | Note |", "|---|---|---|"]
    lines += [
        f"| {k} | {v['value']:,.0f} | {v['note']} |" for k, v in report["assumptions"].items()
    ]
    lines += [
        "",
        "## Annual result (measured auto-route share)",
        "",
        "| Line | Value |",
        "|---|---|",
        f"| Manual process | {_usd(y['manual_cost_usd'])} |",
        f"| Automated: model calls | {_usd(y['model_cost_usd'])} |",
        f"| Automated: platform | {_usd(y['platform_cost_usd'])} |",
        f"| Automated: reviewer time | {_usd(y['reviewer_cost_usd'])} |",
        f"| Automated: total | {_usd(y['automated_cost_usd'])} |",
        f"| **Net saving** | **{_usd(y['net_saving_usd'])}** |",
        f"| Adjuster hours saved | {y['adjuster_hours_saved']:,.0f} |",
        f"| Reviewer minutes per claim | {y['reviewer_minutes_per_claim']:.1f} |",
        f"| Cost per claim, manual | ${y['cost_per_claim_manual_usd']:.2f} |",
        f"| Cost per claim, automated | ${y['cost_per_claim_automated_usd']:.2f} |",
        f"| Payback on the build cost | {_months(y['payback_months'])} |",
        "",
        "## Sensitivity",
        "",
        "| Auto-route share | Assisted minutes | Net saving | Payback |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| {s['auto_route']} ({s['auto_route_share']:.0%}) | {s['assisted_minutes']:.0f} "
        f"| {_usd(s['net_saving_usd'])} | {_months(s['payback_months'])} |"
        for s in report["sensitivity"]
    ]
    lines += [
        "",
        "Not included: claim payouts and leakage, integration with core claims systems, change "
        "management, and the cost of the quality-assurance sample beyond the spot-check minutes.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Cost model and value summary")
    parser.add_argument("--reports-root", type=Path, default=Path("evals/reports"))
    parser.add_argument("--assumptions", type=Path, default=Path("evals/business_case.yaml"))
    args = parser.parse_args()
    report = build(load_measured(args.reports_root), load_assumptions(args.assumptions))
    stem = args.reports_root / "phase5-business-case"
    stem.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    stem.with_suffix(".md").write_text(to_markdown(report))
    print(to_markdown(report))
