"""Voter-set experiment (Phase 5 spec §2): every subset of the extraction voters, priced.

Accuracy and agreement come from re-voting the stored votes in fields.jsonl, as calibration does;
cost and latency come from runs.jsonl. Nothing is replayed, so the experiment is free and fast.
"""

import argparse
import json
from collections.abc import Sequence
from itertools import combinations
from pathlib import Path
from typing import Any

from claims_evals.calibration import TOLERANCE, ece, subset_rows


def voter_sets(models: Sequence[str]) -> list[tuple[str, ...]]:
    return [c for k in range(1, len(models) + 1) for c in combinations(models, k)]


def _accuracy(rows: Sequence[dict[str, Any]]) -> float | None:
    return round(sum(r["correct"] for r in rows) / len(rows), 4) if rows else None


def score_set(
    rows: Sequence[dict[str, Any]], runs: Sequence[dict[str, Any]], combo: Sequence[str]
) -> dict[str, Any]:
    sub = subset_rows(rows, combo)
    full = [r for r in sub if r["agreement"] + TOLERANCE >= 1.0]
    wrong = sum(not r["correct"] for r in full)
    n_claims = len({r["claim_id"] for r in runs})
    priced = [r for r in runs if r["model"] in combo]
    return {
        "name": "+".join(combo),
        "models": list(combo),
        "accuracy": _accuracy(sub),
        "accuracy_clean": _accuracy([r for r in sub if not r["messy"]]),
        "accuracy_messy": _accuracy([r for r in sub if r["messy"]]),
        "gate_pass_share": round(len(full) / len(sub), 4),
        "wrong_at_full_agreement": wrong,
        "wrong_at_full_agreement_share": round(wrong / len(sub), 4),
        "ece": round(ece(sub), 4) if len(combo) > 1 else None,  # one model has no signal
        "cost_per_claim_usd": round(sum(r["cost_usd"] for r in priced) / n_claims, 4),
        "latency_ms_per_claim": round(sum(r["latency_ms"] for r in priced) / n_claims),
    }


def mark_frontier(sets: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """On the frontier unless another set is no costlier, no riskier, and better on one."""

    def dominates(o: dict[str, Any], s: dict[str, Any]) -> bool:
        cost, risk = "cost_per_claim_usd", "wrong_at_full_agreement"
        return (o[cost] <= s[cost] and o[risk] <= s[risk]) and (
            o[cost] < s[cost] or o[risk] < s[risk]
        )

    for s in sets:
        s["frontier"] = not any(dominates(o, s) for o in sets if o is not s)
    return sets


def build(
    rows: Sequence[dict[str, Any]],
    runs: Sequence[dict[str, Any]],
    models: Sequence[str],
    *,
    split: str = "test",
) -> dict[str, Any]:
    sets = mark_frontier([score_set(rows, runs, combo) for combo in voter_sets(models)])
    sets.sort(key=lambda s: (s["cost_per_claim_usd"], s["name"]))
    return {
        "split": split,
        "n_claims": len({r["claim_id"] for r in runs}),
        "n_fields": sum(r["critical"] for r in rows),
        "models": list(models),
        "sets": sets,
    }


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def to_markdown(report: dict[str, Any]) -> str:
    lines = [
        f"# Phase 5 voter-set experiment ({report['split']} split)",
        "",
        f"- {report['n_claims']} claims, {report['n_fields']} critical fields; every subset of "
        f"{', '.join(f'`{m}`' for m in report['models'])} re-voted from the stored votes",
        "- Gate: a field passes only at full agreement (min_agreement 1.0)",
        "",
        "| Voters | Cost/claim | Clean | Messy | Gate pass | Wrong at full agreement | ECE "
        "| Frontier |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for s in report["sets"]:
        ece_text = "n/a" if s["ece"] is None else f"{s['ece']:.4f}"
        lines.append(
            f"| {s['name']} | ${s['cost_per_claim_usd']:.4f} | {_pct(s['accuracy_clean'])} "
            f"| {_pct(s['accuracy_messy'])} | {_pct(s['gate_pass_share'])} "
            f"| {s['wrong_at_full_agreement']} | {ece_text} | {'yes' if s['frontier'] else ''} |"
        )
    lines += [
        "",
        "Wrong at full agreement counts critical fields that are wrong although every voter in "
        "the set agreed, so the gate lets them through. A single model always agrees with itself, "
        "so every error it makes counts. A set is on the frontier when no other set is both "
        "cheaper and lets fewer errors through.",
    ]
    return "\n".join(lines) + "\n"


def main() -> None:
    from claims_core.settings import CoreSettings
    from claims_core.trust.prompts import PROMPT_VERSION
    from claims_evals.extraction import ENSEMBLE

    parser = argparse.ArgumentParser(description="Voter-set experiment from stored votes")
    parser.add_argument("--split", choices=["dev", "test"], default="test")
    parser.add_argument("--results-root", type=Path, default=Path("evals/results"))
    parser.add_argument("--reports-root", type=Path, default=Path("evals/reports"))
    args = parser.parse_args()

    run_dir = args.results_root / args.split / ENSEMBLE / PROMPT_VERSION
    rows = [json.loads(line) for line in (run_dir / "fields.jsonl").read_text().splitlines()]
    runs = [json.loads(line) for line in (run_dir / "runs.jsonl").read_text().splitlines()]
    models = [p.model for p in CoreSettings().extraction_models]
    report = build(rows, runs, models, split=args.split)
    args.reports_root.mkdir(parents=True, exist_ok=True)
    stem = args.reports_root / f"phase5-voter-sets-{args.split}"
    stem.with_suffix(".json").write_text(json.dumps(report, indent=2) + "\n")
    stem.with_suffix(".md").write_text(to_markdown(report))
    print(to_markdown(report))
