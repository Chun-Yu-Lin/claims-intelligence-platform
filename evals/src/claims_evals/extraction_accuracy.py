import argparse
import json
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from claims_core.db.connection import create_pool
from claims_core.db.trust_repo import TrustRepository
from claims_core.settings import CoreSettings
from claims_core.trust.agreement import normalise
from claims_core.trust.schemas import CRITICAL_FIELDS, field_key
from synthdata.truth import TruthClaim

TARGET_CLEAN = 0.95  # spec §1.4


@dataclass(frozen=True)
class AccuracyReport:
    n_claims: int
    overall: float
    per_field: dict[str, float]


def score_claim(truth: TruthClaim, extracted: Mapping[str, Any]) -> dict[str, bool]:
    scores = {}
    for doc_type, names in CRITICAL_FIELDS.items():
        expected = truth.doc_truth(doc_type).model_dump(mode="json")
        for name in names:
            key = field_key(doc_type, name)
            scores[key] = key in extracted and normalise(extracted[key]) == normalise(
                expected[name]
            )
    return scores


def summarise(scores: Sequence[dict[str, bool]]) -> AccuracyReport:
    keys = list(scores[0])
    per_field = {k: sum(s[k] for s in scores) / len(scores) for k in keys}
    total = sum(sum(s.values()) for s in scores)
    return AccuracyReport(
        n_claims=len(scores), overall=total / (len(scores) * len(keys)), per_field=per_field
    )


def to_markdown(report: AccuracyReport) -> str:
    status = "meets" if report.overall >= TARGET_CLEAN else "below"
    lines = [
        "# Phase 1 extraction accuracy (clean documents)",
        "",
        f"- Claims: {report.n_claims}",
        f"- Overall critical-field accuracy: **{report.overall:.1%}** "
        f"({status} the {TARGET_CLEAN:.0%} target)",
        "",
        "| Field | Accuracy |",
        "|---|---|",
    ]
    lines += [f"| {k} | {v:.1%} |" for k, v in sorted(report.per_field.items())]
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Score extracted fields against ground truth")
    parser.add_argument("--data-dir", type=Path, default=Path("data/synth/v1"))
    parser.add_argument("--out", type=Path, default=Path("evals/reports/phase1-extraction"))
    args = parser.parse_args()

    pool = create_pool(CoreSettings().database_url)
    trust = TrustRepository(pool)
    scores = []
    try:
        for line in (args.data_dir / "manifest.jsonl").read_text().splitlines():
            entry = json.loads(line)
            truth = TruthClaim.model_validate_json(
                (args.data_dir / entry["truth_path"]).read_text()
            )
            fields = trust.latest_fields(truth.claim_id)
            if not fields:
                continue  # not extracted yet
            scores.append(score_claim(truth, {k: f.value for k, f in fields.items()}))
    finally:
        pool.close()
    if not scores:
        raise SystemExit("no extracted claims found - run the pipeline first (make up)")

    report = summarise(scores)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(json.dumps(asdict(report), indent=2))
    args.out.with_suffix(".md").write_text(to_markdown(report))
    print(to_markdown(report))
