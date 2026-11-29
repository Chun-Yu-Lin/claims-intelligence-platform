import hashlib
import json
import re

import pytest

from claims_core.adapters.cassette_llm import CassetteLLMClient
from claims_core.adapters.fake_llm import FakeLLMClient
from claims_core.trust.extractor import ExtractionConfig, LLMCallFailed, Pricing
from claims_evals.extraction import (
    CheckRow,
    ClaimResult,
    FieldRow,
    evaluate_split,
    load_split,
    summarise,
    to_markdown,
    write_outputs,
)
from synthdata.dataset import write_dataset
from synthdata.photos import PhotoLibrary
from synthdata.testing import build_fake_library
from synthdata.truth import TruthClaim

CONFIGS = [
    ExtractionConfig(model=m, temperature=None, pricing=Pricing(0.10, 0.50), backoff_seconds=0.0)
    for m in ("fake-g", "fake-c", "fake-o")
]


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    root = tmp_path_factory.mktemp("eval")
    photos = PhotoLibrary(build_fake_library(root / "photos"))
    return write_dataset(root / "v2", n=4, seed=11, narratives=None, photos=photos)


def gold_by_sha(data_dir):
    gold = {}
    for entry in load_split(data_dir, "dev"):
        truth = TruthClaim.model_validate_json((data_dir / entry["truth_path"]).read_text())
        for d in entry["documents"]:
            sha = hashlib.sha256((data_dir / d["path"]).read_bytes()).hexdigest()
            gold[sha] = truth.gold(d["doc_key"])
    return gold


def responder(gold, tweak=lambda g: g):
    return lambda req: json.dumps(tweak(dict(gold[hashlib.sha256(req.document).hexdigest()])))


def test_record_then_replay_scores_a_perfect_extractor_at_100_percent(dataset, tmp_path):
    inner = FakeLLMClient(responder(gold_by_sha(dataset)))
    recorder = CassetteLLMClient(tmp_path / "cassettes", mode="record", inner=inner)
    recorded = evaluate_split(dataset, "dev", recorder, CONFIGS, workers=4)
    replay = CassetteLLMClient(tmp_path / "cassettes", mode="replay")
    replayed = evaluate_split(dataset, "dev", replay, CONFIGS, workers=4)

    report = summarise(replayed)
    assert summarise(recorded) == report
    assert report["n_claims"] == 4
    assert report["critical"]["all"]["accuracy"] == 1.0
    assert "photo.standing_water" in report["by_field"]
    assert all(c["fp"] == c["fn"] == 0 for c in report["checks"].values())
    assert report["cost_per_claim_usd"] > 0

    write_outputs(
        replayed,
        report,
        split="dev",
        models=["fake-g", "fake-c", "fake-o"],
        prompt_version="extract-v2",
        results_root=tmp_path / "results",
        reports_root=tmp_path / "reports",
    )
    rows = (tmp_path / "results/dev/ensemble/extract-v2/fields.jsonl").read_text().splitlines()
    assert len(rows) == sum(len(r.rows) for r in replayed)
    first = json.loads(rows[0])
    assert set(first["votes"]) == {"fake-g", "fake-c", "fake-o"} and first["failed"] == []
    assert (tmp_path / "reports/phase2b-extraction-dev.md").exists()

    runs = (tmp_path / "results/dev/ensemble/extract-v2/runs.jsonl").read_text().splitlines()
    assert len(runs) == sum(len(r.runs) for r in replayed)
    assert set(json.loads(runs[0])) == {
        "claim_id",
        "doc_key",
        "model",
        "cost_usd",
        "latency_ms",
        "failed",
    }
    for res in replayed:
        assert sum(r.cost_usd for r in res.runs) == pytest.approx(res.cost_usd)
        assert len(res.runs) == 3 * len({r.doc_key for r in res.runs})  # one per doc and model


def test_replay_without_recordings_fails_loudly(dataset, tmp_path):
    replay = CassetteLLMClient(tmp_path / "empty", mode="replay")
    with pytest.raises(LLMCallFailed, match="CassetteMiss"):  # retried, then surfaced
        evaluate_split(dataset, "dev", replay, CONFIGS, workers=1, limit=1)


def test_wrong_values_are_counted_and_sliced(dataset):
    def break_totals(g):
        return {**g, "total_amount": 1.0} if "total_amount" in g else g

    llm = FakeLLMClient(responder(gold_by_sha(dataset), break_totals))
    report = summarise(evaluate_split(dataset, "dev", llm, CONFIGS, workers=2))
    assert report["by_field"]["plumber_invoice.total_amount"]["accuracy"] == 0.0
    assert report["by_field"]["fnol.policy_number"]["accuracy"] == 1.0
    assert report["critical"]["all"]["accuracy"] < 1.0
    arithmetic = report["checks"]["rule.estimate_arithmetic"]
    assert arithmetic["tp"] + arithmetic["fp"] == 4  # a total of 1.0 never adds up


def row(messy, correct, mess=()):
    return FieldRow(
        claim_id="C",
        split="dev",
        scenario="burst_pipe",
        messy=messy,
        doc_key="plumber_invoice",
        doc_type="plumber_invoice",
        field="total_amount",
        critical=True,
        gold=1,
        predicted=1 if correct else 2,
        agreement=1.0,
        votes={"m": 1},
        failed=[],
        correct=correct,
        mess=list(mess),
    )


def test_summarise_splits_clean_and_messy_and_counts_check_outcomes():
    results = [
        ClaimResult(
            rows=[row(False, True), row(False, True)],
            checks=[CheckRow("C1", "burst_pipe", "rule.a", False, False)],
            cost_usd=0.1,
            latency_ms=10,
        ),
        ClaimResult(
            rows=[row(True, True, ["scan"]), row(True, False, ["scan", "missing_field"])],
            checks=[CheckRow("C2", "inflated_estimate", "rule.a", True, True)],
            cost_usd=0.3,
            latency_ms=30,
        ),
    ]
    report = summarise(results)
    assert report["critical"]["clean"] == {"n": 2, "accuracy": 1.0}
    assert report["critical"]["messy"] == {"n": 2, "accuracy": 0.5}
    assert report["by_mess"]["scan"]["accuracy"] == 0.5
    assert report["by_mess"]["missing_field"]["accuracy"] == 0.0
    assert report["by_mess"]["none"]["n"] == 2
    assert report["checks"]["rule.a"] == {"tp": 1, "fp": 0, "fn": 0, "tn": 1}
    assert report["check_flags_by_scenario"]["rule.a"] == {
        "burst_pipe": 0.0,
        "inflated_estimate": 1.0,
    }
    assert report["cost_per_claim_usd"] == 0.2
    md = to_markdown(report, split="dev", models=["m"], prompt_version="p")
    assert "| Clean packets | 2 | 100.0% | 95% |" in md
    assert "| Messy packets | 2 | 50.0% | 90% |" in md
    assert re.search(r"\d{4}-\d{2}-\d{2}", md) is None  # no dates in report content


def test_a_failing_model_lowers_agreement_and_is_recorded(dataset):
    gold = gold_by_sha(dataset)

    def responder_with_outage(req):
        if req.model == "fake-o":
            return TimeoutError("down")
        return json.dumps(gold[hashlib.sha256(req.document).hexdigest()])

    results = evaluate_split(
        dataset, "dev", FakeLLMClient(responder_with_outage), CONFIGS, workers=2, limit=1
    )
    r = results[0].rows[0]
    assert r.agreement == 2 / 3 and r.failed == ["fake-o"]
    assert set(r.votes) == {"fake-g", "fake-c"}
    failed = {run.model for run in results[0].runs if run.failed}
    assert failed == {"fake-o"}
