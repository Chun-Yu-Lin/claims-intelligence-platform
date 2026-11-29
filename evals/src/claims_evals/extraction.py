"""Extraction eval (Phase 2b): one run per model plan over a dataset split, voted and scored.

The same extract_document + aggregate_document_runs code the trust worker runs, called through
per-model cassettes: `record` pays only for calls not yet recorded; `replay` is free and offline.
"""

import argparse
import hashlib
import json
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from claims_core.adapters.factory import build_llm_client
from claims_core.domain.enums import DocType
from claims_core.domain.models import Document, ExtractionRun
from claims_core.ports import LLMClient
from claims_core.settings import CoreSettings
from claims_core.trust.agreement import aggregate_document_runs, normalise
from claims_core.trust.checks import run_rule_checks
from claims_core.trust.extractor import ExtractionConfig, LLMCallFailed, extract_document
from claims_core.trust.prompts import PROMPT_VERSION
from claims_core.trust.schemas import CRITICAL_FIELDS
from synthdata.truth import TruthClaim

TARGETS = {"clean": 0.95, "messy": 0.90}  # domain spec §1.4
EVAL_ACTOR = "system:eval"
ENSEMBLE = "ensemble"  # results directory name for the voted, multi-model extraction


@dataclass(frozen=True)
class FieldRow:
    claim_id: str
    split: str
    scenario: str
    messy: bool
    doc_key: str
    doc_type: str
    field: str
    critical: bool
    gold: Any
    predicted: Any
    agreement: float
    votes: dict[str, Any]  # model -> value, successful runs only
    failed: list[str]  # models whose call failed
    correct: bool
    mess: list[str]


@dataclass(frozen=True)
class CheckRow:
    claim_id: str
    scenario: str
    check_id: str
    expected_flag: bool
    actual_flag: bool


@dataclass(frozen=True)
class RunRow:
    """One model call on one document: what the voter-set experiment prices."""

    claim_id: str
    doc_key: str
    model: str
    cost_usd: float
    latency_ms: int
    failed: bool


@dataclass(frozen=True)
class ClaimResult:
    rows: list[FieldRow]
    checks: list[CheckRow]
    cost_usd: float
    latency_ms: int
    runs: list[RunRow] = field(default_factory=list)


def load_split(data_dir: Path, split: str) -> list[dict[str, Any]]:
    entries = (json.loads(line) for line in (data_dir / "manifest.jsonl").read_text().splitlines())
    return [e for e in entries if e["split"] == split]


def _gold_fields(truth: TruthClaim) -> dict[str, Any]:
    return {
        f"{key}.{name}": value
        for key, _ in truth.document_keys()
        for name, value in truth.gold(key).items()
    }


def _safe_extract(
    llm: LLMClient, doc: Document, data: bytes, config: ExtractionConfig
) -> ExtractionRun:
    """A failed call becomes a failed run (a disagreeing vote), as in the trust worker."""
    try:
        return extract_document(llm, doc, data, run_index=1, config=config)
    except LLMCallFailed as exc:
        return ExtractionRun(
            document_id=doc.document_id,
            model=config.model,
            prompt_version=PROMPT_VERSION,
            run_index=1,
            output=None,
            error=str(exc)[:500],
        )


def evaluate_claim(
    entry: dict[str, Any],
    data_dir: Path,
    llm: LLMClient,
    configs: Sequence[ExtractionConfig],
    *,
    workers: int,
) -> ClaimResult:
    truth = TruthClaim.model_validate_json((data_dir / entry["truth_path"]).read_text())
    docs = []
    for d in entry["documents"]:
        path = data_dir / d["path"]
        data = path.read_bytes()
        doc = Document(
            claim_id=truth.claim_id,
            doc_type=DocType(d["doc_type"]),
            uri=path.resolve().as_uri(),
            sha256=hashlib.sha256(data).hexdigest(),
            page_count=d["page_count"],
        )
        docs.append((d, doc, data))

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {
            (d["doc_key"], c.model): pool.submit(_safe_extract, llm, doc, data, c)
            for d, doc, data in docs
            for c in configs
        }
        all_runs = {k: f.result() for k, f in futures.items()}
    misses = [r.error for r in all_runs.values() if r.error and "CassetteMiss" in r.error]
    if misses:  # replay must fail loudly, not score a missing recording as a failed vote
        raise LLMCallFailed(misses[0])

    rows, runs, predicted, cost, latency = [], [], {}, 0.0, 0
    for d, doc, _ in docs:
        key = d["doc_key"]
        doc_runs = [all_runs[(key, c.model)] for c in configs]
        runs += [
            RunRow(truth.claim_id, key, r.model, float(r.cost_usd), r.latency_ms, r.output is None)
            for r in doc_runs
        ]
        cost += sum(float(r.cost_usd) for r in doc_runs)
        latency += sum(r.latency_ms for r in doc_runs)
        gold = truth.gold(key)
        critical = set(CRITICAL_FIELDS.get(doc.doc_type, ()))
        for f in aggregate_document_runs(
            truth.claim_id,
            doc.doc_type,
            doc_runs,
            created_by=EVAL_ACTOR,
            key=key,
            planned=len(configs),
        ):
            name = f.field_name.split(".", 1)[1]
            predicted[f.field_name] = f.value
            rows.append(
                FieldRow(
                    claim_id=truth.claim_id,
                    split=truth.split,
                    scenario=truth.scenario.value,
                    messy=truth.messy,
                    doc_key=key,
                    doc_type=doc.doc_type.value,
                    field=name,
                    critical=name in critical,
                    gold=gold[name],
                    predicted=f.value,
                    agreement=f.agreement,
                    votes={r.model: r.output.get(name) for r in doc_runs if r.output is not None},
                    failed=[r.model for r in doc_runs if r.output is None],
                    correct=normalise(f.value) == normalise(gold[name]),
                    mess=list(d["mess"]),
                )
            )

    expected = {
        c.check_id: not c.passed for c in run_rule_checks(truth.claim_id, _gold_fields(truth))
    }
    actual = {c.check_id: not c.passed for c in run_rule_checks(truth.claim_id, predicted)}
    checks = [
        CheckRow(
            truth.claim_id, truth.scenario.value, check_id, expected[check_id], actual[check_id]
        )
        for check_id in expected
    ]
    return ClaimResult(
        rows=rows, checks=checks, cost_usd=round(cost, 6), latency_ms=latency, runs=runs
    )


def evaluate_split(
    data_dir: Path,
    split: str,
    llm: LLMClient,
    configs: Sequence[ExtractionConfig],
    *,
    workers: int = 8,
    limit: int | None = None,
    progress: Callable[[str], None] | None = None,
) -> list[ClaimResult]:
    entries = load_split(data_dir, split)[:limit]
    results = []
    for i, entry in enumerate(entries, start=1):
        results.append(evaluate_claim(entry, data_dir, llm, configs, workers=workers))
        if progress:
            progress(f"[{i}/{len(entries)}] {entry['claim_id']}")
    return results


def _accuracy(rows: Sequence[FieldRow]) -> dict[str, Any]:
    n = len(rows)
    return {"n": n, "accuracy": round(sum(r.correct for r in rows) / n, 4) if n else None}


def _group(
    rows: Sequence[FieldRow], key: Callable[[FieldRow], Iterable[str]]
) -> dict[str, dict[str, Any]]:
    buckets: dict[str, list[FieldRow]] = defaultdict(list)
    for r in rows:
        for k in key(r):
            buckets[k].append(r)
    return {k: _accuracy(v) for k, v in sorted(buckets.items())}


def summarise(results: Sequence[ClaimResult]) -> dict[str, Any]:
    critical = [r for res in results for r in res.rows if r.critical]
    confusion: dict[str, dict[str, int]] = {}
    flags: dict[str, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for c in (c for res in results for c in res.checks):
        counts = confusion.setdefault(c.check_id, {"tp": 0, "fp": 0, "fn": 0, "tn": 0})
        outcome = ("t" if c.expected_flag == c.actual_flag else "f") + (
            "p" if c.actual_flag else "n"
        )
        counts[outcome] += 1
        flags[c.check_id][c.scenario].append(c.actual_flag)
    n = len(results)
    return {
        "n_claims": n,
        "critical": {
            "clean": _accuracy([r for r in critical if not r.messy]),
            "messy": _accuracy([r for r in critical if r.messy]),
            "all": _accuracy(critical),
        },
        "by_field": _group(critical, lambda r: [f"{r.doc_type}.{r.field}"]),
        "by_doc_type": _group(critical, lambda r: [r.doc_type]),
        "by_mess": _group(critical, lambda r: r.mess or ["none"]),
        "by_scenario": _group(critical, lambda r: [r.scenario]),
        "checks": dict(sorted(confusion.items())),
        "check_flags_by_scenario": {
            check_id: {s: round(sum(v) / len(v), 4) for s, v in sorted(by_s.items())}
            for check_id, by_s in sorted(flags.items())
        },
        "cost_per_claim_usd": round(sum(r.cost_usd for r in results) / n, 4) if n else 0.0,
        "latency_ms_per_claim": round(sum(r.latency_ms for r in results) / n) if n else 0,
    }


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.1%}"


def to_markdown(
    report: dict[str, Any], *, split: str, models: Sequence[str], prompt_version: str
) -> str:
    crit = report["critical"]
    lines = [
        f"# Phase 2b extraction eval ({split} split)",
        "",
        f"- Models {', '.join(f'`{m}`' for m in models)} (one run each, majority vote), "
        f"prompt `{prompt_version}`, {report['n_claims']} claims",
        f"- Extraction cost per claim: ${report['cost_per_claim_usd']:.4f}; "
        f"summed call latency per claim: {report['latency_ms_per_claim']} ms",
        "",
        "## Critical-field accuracy",
        "",
        "| Packets | Fields | Accuracy | Target |",
        "|---|---|---|---|",
        f"| Clean packets | {crit['clean']['n']} | {_pct(crit['clean']['accuracy'])} | "
        f"{TARGETS['clean']:.0%} |",
        f"| Messy packets | {crit['messy']['n']} | {_pct(crit['messy']['accuracy'])} | "
        f"{TARGETS['messy']:.0%} |",
        f"| All | {crit['all']['n']} | {_pct(crit['all']['accuracy'])} | |",
    ]
    for title, key in (
        ("By field", "by_field"),
        ("By document type", "by_doc_type"),
        ("By mess transform", "by_mess"),
        ("By scenario", "by_scenario"),
    ):
        lines += ["", f"## {title}", "", "| Slice | Fields | Accuracy |", "|---|---|---|"]
        lines += [f"| {k} | {v['n']} | {_pct(v['accuracy'])} |" for k, v in report[key].items()]
    lines += [
        "",
        "## Rule checks vs expected flags",
        "",
        "Expected flags come from running the same checks on the gold values.",
        "",
        "| Check | TP | FP | FN | TN |",
        "|---|---|---|---|---|",
    ]
    lines += [
        f"| {check_id} | {c['tp']} | {c['fp']} | {c['fn']} | {c['tn']} |"
        for check_id, c in report["checks"].items()
    ]
    by_scenario = report["check_flags_by_scenario"]
    scenarios = sorted({s for by_s in by_scenario.values() for s in by_s})
    lines += [
        "",
        "## Share of claims flagged, by scenario",
        "",
        "| Check | " + " | ".join(scenarios) + " |",
        "|---" * (len(scenarios) + 1) + "|",
    ]
    lines += [
        f"| {check_id} | " + " | ".join(_pct(by_s.get(s)) for s in scenarios) + " |"
        for check_id, by_s in by_scenario.items()
    ]
    return "\n".join(lines) + "\n"


def write_outputs(
    results: Sequence[ClaimResult],
    report: dict[str, Any],
    *,
    split: str,
    models: Sequence[str],
    prompt_version: str,
    results_root: Path,
    reports_root: Path,
) -> None:
    run_dir = results_root / split / ENSEMBLE / prompt_version
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "fields.jsonl").write_text(
        "".join(json.dumps(asdict(r)) + "\n" for res in results for r in res.rows)
    )
    (run_dir / "checks.jsonl").write_text(
        "".join(json.dumps(asdict(c)) + "\n" for res in results for c in res.checks)
    )
    (run_dir / "runs.jsonl").write_text(
        "".join(json.dumps(asdict(r)) + "\n" for res in results for r in res.runs)
    )
    reports_root.mkdir(parents=True, exist_ok=True)
    (reports_root / f"phase2b-extraction-{split}.json").write_text(json.dumps(report, indent=2))
    (reports_root / f"phase2b-extraction-{split}.md").write_text(
        to_markdown(report, split=split, models=models, prompt_version=prompt_version)
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Extraction eval over a dataset split")
    parser.add_argument("--data-dir", type=Path, default=Path("data/synth/v2"))
    parser.add_argument("--split", choices=["dev", "test"], required=True)
    parser.add_argument("--mode", choices=["record", "replay"], default="replay")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--cassette-root", type=Path, default=Path("evals/cassettes"))
    parser.add_argument("--results-root", type=Path, default=Path("evals/results"))
    parser.add_argument("--reports-root", type=Path, default=Path("evals/reports"))
    args = parser.parse_args()

    settings = CoreSettings().model_copy(update={"cassette_dir": args.cassette_root})
    configs = [ExtractionConfig.from_plan(p) for p in settings.extraction_models]
    models = [c.model for c in configs]
    llm = build_llm_client(settings, mode=args.mode)
    results = evaluate_split(
        args.data_dir,
        args.split,
        llm,
        configs,
        workers=args.workers,
        limit=args.limit,
        progress=lambda msg: print(msg, flush=True),
    )
    report = summarise(results)
    write_outputs(
        results,
        report,
        split=args.split,
        models=models,
        prompt_version=PROMPT_VERSION,
        results_root=args.results_root,
        reports_root=args.reports_root,
    )
    print(to_markdown(report, split=args.split, models=models, prompt_version=PROMPT_VERSION))
