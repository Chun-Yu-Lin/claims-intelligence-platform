"""CI eval gate (Phase 4 spec §6): committed reports must meet the domain-spec targets."""

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal


@dataclass(frozen=True)
class Check:
    report: str
    path: tuple[str, ...]
    op: Literal[">=", "<="]
    target: float
    label: str


CHECKS = [
    Check(
        "phase2b-extraction-test",
        ("critical", "clean", "accuracy"),
        ">=",
        0.95,
        "extraction accuracy, clean",
    ),
    Check(
        "phase2b-extraction-test",
        ("critical", "messy", "accuracy"),
        ">=",
        0.90,
        "extraction accuracy, messy",
    ),
    Check("phase2b-calibration-test", ("ece",), "<=", 0.05, "ECE"),
    Check("phase3-retrieval", ("recall",), ">=", 0.90, "retrieval recall@5"),
    Check("phase3-agent-test", ("citation_accuracy",), ">=", 0.90, "citation accuracy"),
    Check("phase3-agent-test", ("wrong_auto_routes",), "<=", 0.02, "wrong auto-routes"),
]


def _value(data: dict[str, Any], path: tuple[str, ...]) -> float:
    for key in path:
        data = data[key]
    return float(data)


def evaluate(reports_root: Path) -> list[str]:
    """Failure messages, one per missed target or missing report; empty means pass."""
    failures = []
    for c in CHECKS:
        path = reports_root / f"{c.report}.json"
        if not path.exists():
            failures.append(f"missing report {c.report} ({c.label})")
            continue
        value = _value(json.loads(path.read_text()), c.path)
        ok = value >= c.target if c.op == ">=" else value <= c.target
        if not ok:
            failures.append(f"{c.label}: {value:.4g} (target {c.op} {c.target})")
    return failures


def main() -> None:
    parser = argparse.ArgumentParser(description="Fail when an eval metric misses its target")
    parser.add_argument("--reports-root", type=Path, default=Path("evals/reports"))
    args = parser.parse_args()
    failures = evaluate(args.reports_root)
    for c in CHECKS:
        failed = any(f.startswith(c.label) or f.endswith(f"({c.label})") for f in failures)
        print(f"{'FAIL' if failed else 'ok  '} {c.label}")
    if failures:
        print("\n".join(failures), file=sys.stderr)
        sys.exit(1)
