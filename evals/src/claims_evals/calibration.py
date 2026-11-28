"""Calibration of field agreement against correctness (Phase 2b spec §4.2).

Reads fields.jsonl from the extraction eval. Every number is recomputed from the stored votes,
so comparing model subsets costs nothing.
"""

import argparse
import json
from collections import defaultdict
from collections.abc import Sequence
from itertools import combinations
from pathlib import Path
from typing import Any

from claims_core.trust.agreement import majority, normalise

ECE_TARGET = 0.05  # domain spec §1.4
TOLERANCE = 1e-6  # agreement levels are fractions such as 2/3


def _critical(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in rows if r["critical"]]


def reliability(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[float, list[dict[str, Any]]] = defaultdict(list)
    for r in _critical(rows):
        buckets[round(r["agreement"], 4)].append(r)
    return [
        {
            "level": level,
            "n": len(v),
            "accuracy": sum(r["correct"] for r in v) / len(v),
            "confidence": sum(r["agreement"] for r in v) / len(v),
        }
        for level, v in sorted(buckets.items(), reverse=True)
    ]


def ece(rows: Sequence[dict[str, Any]]) -> float:
    table = reliability(rows)
    n = sum(b["n"] for b in table)
    return sum(b["n"] / n * abs(b["accuracy"] - b["confidence"]) for b in table) if n else 0.0


def catch_and_alarms(rows: Sequence[dict[str, Any]], threshold: float) -> dict[str, Any]:
    """Errors the gate catches (agreement below threshold) and correct fields it flags."""
    crit = _critical(rows)
    low = [r for r in crit if r["agreement"] + TOLERANCE < threshold]
    errors = sum(not r["correct"] for r in crit)
    correct = len(crit) - errors
    caught = sum(not r["correct"] for r in low)
    alarms = sum(r["correct"] for r in low)
    return {
        "threshold": threshold,
        "errors": errors,
        "caught": caught,
        "catch_rate": caught / errors if errors else None,
        "correct": correct,
        "alarms": alarms,
        "alarm_rate": alarms / correct if correct else None,
    }


def subset_rows(rows: Sequence[dict[str, Any]], models: Sequence[str]) -> list[dict[str, Any]]:
    """Re-vote each critical row using only `models`, in their plan order."""
    out = []
    for r in _critical(rows):
        votes = [r["votes"][m] for m in models if m in r["votes"]]
        value, agreement = majority(votes, planned=len(models))
        correct = bool(votes) and normalise(value) == normalise(r["gold"])
        out.append({**r, "predicted": value, "agreement": agreement, "correct": correct})
    return out


def calibrate(rows: Sequence[dict[str, Any]], models: Sequence[str], threshold: float) -> dict:
    subsets: dict[str, dict[str, Any]] = {}
    for k in range(1, len(models) + 1):
        for combo in combinations(models, k):
            sub = subset_rows(rows, combo)
            entry: dict[str, Any] = {"accuracy": sum(r["correct"] for r in sub) / len(sub)}
            if k > 1:  # a single model has no agreement signal
                entry |= {"ece": ece(sub), **catch_and_alarms(sub, threshold)}
            subsets["+".join(combo)] = entry
    return {
        "n_fields": len(_critical(rows)),
        "models": list(models),
        "reliability": reliability(rows),
        "ece": ece(rows),
        "gate": catch_and_alarms(rows, threshold),
        "subsets": subsets,
    }


def _pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.1%}"


def to_markdown(report: dict[str, Any], *, split: str) -> str:
    g = report["gate"]
    lines = [
        f"# Phase 2b calibration ({split} split)",
        "",
        f"- {report['n_fields']} critical fields; voters: {', '.join(report['models'])}",
        f"- ECE {report['ece']:.4f} (target ≤{ECE_TARGET})",
        f"- Gate at agreement ≥ {g['threshold']:.4g}: catches {g['caught']} of {g['errors']} "
        f"errors ({_pct(g['catch_rate'])}); flags {g['alarms']} of {g['correct']} correct "
        f"fields ({_pct(g['alarm_rate'])})",
        "",
        "## Reliability",
        "",
        "| Agreement | Fields | Accuracy |",
        "|---|---|---|",
        *[
            f"| {b['level']:.4g} | {b['n']} | {_pct(b['accuracy'])} |"
            for b in report["reliability"]
        ],
        "",
        "## What each model adds",
        "",
        "Votes re-counted for each subset of models. A single model has no agreement signal, so "
        "only its accuracy is shown.",
        "",
        "| Voters | Accuracy | ECE | Errors caught | Correct fields flagged |",
        "|---|---|---|---|---|",
    ]
    for name, s in report["subsets"].items():
        if "ece" in s:
            lines.append(
                f"| {name} | {_pct(s['accuracy'])} | {s['ece']:.4f} | "
                f"{s['caught']}/{s['errors']} | {s['alarms']}/{s['correct']} |"
            )
        else:
            lines.append(f"| {name} | {_pct(s['accuracy'])} | | | |")
    return "\n".join(lines) + "\n"


def main() -> None:
    from claims_core.settings import CoreSettings
    from claims_core.trust.prompts import PROMPT_VERSION
    from claims_evals.extraction import ENSEMBLE

    parser = argparse.ArgumentParser(description="Calibration report from fields.jsonl")
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--threshold", type=float, default=1.0)
    parser.add_argument("--results-root", type=Path, default=Path("evals/results"))
    parser.add_argument("--reports-root", type=Path, default=Path("evals/reports"))
    args = parser.parse_args()

    path = args.results_root / args.split / ENSEMBLE / PROMPT_VERSION / "fields.jsonl"
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    models = [p.model for p in CoreSettings().extraction_models]
    report = calibrate(rows, models, args.threshold)
    args.reports_root.mkdir(parents=True, exist_ok=True)
    stem = args.reports_root / f"phase2b-calibration-{args.split}"
    stem.with_suffix(".json").write_text(json.dumps(report, indent=2))
    stem.with_suffix(".md").write_text(to_markdown(report, split=args.split))
    print(to_markdown(report, split=args.split))
