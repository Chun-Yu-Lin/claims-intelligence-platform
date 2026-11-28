import json

from claims_evals.gate import CHECKS, evaluate


def write(root, name, data):
    (root / f"{name}.json").write_text(json.dumps(data))


def passing(root):
    write(
        root,
        "phase2b-extraction-test",
        {"critical": {"clean": {"accuracy": 0.99}, "messy": {"accuracy": 0.98}}},
    )
    write(root, "phase2b-calibration-test", {"ece": 0.004})
    write(root, "phase3-retrieval", {"recall": 1.0})
    write(root, "phase3-agent-test", {"citation_accuracy": 0.98, "wrong_auto_routes": 0.0})


def test_committed_style_reports_pass(tmp_path):
    passing(tmp_path)
    assert evaluate(tmp_path) == []
    assert len(CHECKS) == 6


def test_each_miss_is_reported(tmp_path):
    passing(tmp_path)
    write(tmp_path, "phase2b-calibration-test", {"ece": 0.2})
    write(tmp_path, "phase3-agent-test", {"citation_accuracy": 0.5, "wrong_auto_routes": 0.1})
    failures = evaluate(tmp_path)
    assert len(failures) == 3
    assert any("ECE" in f and "0.2" in f for f in failures)


def test_missing_report_fails(tmp_path):
    passing(tmp_path)
    (tmp_path / "phase3-retrieval.json").unlink()
    assert any("missing report phase3-retrieval" in f for f in evaluate(tmp_path))
