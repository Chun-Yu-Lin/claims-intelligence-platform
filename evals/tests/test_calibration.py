import pytest

from claims_core.trust.agreement import majority, normalise
from claims_evals.calibration import calibrate, catch_and_alarms, ece, reliability, subset_rows


def r(gold, votes, failed=(), critical=True):
    value, agreement = majority(list(votes.values()), planned=len(votes) + len(failed))
    return {
        "gold": gold,
        "votes": votes,
        "failed": list(failed),
        "critical": critical,
        "predicted": value,
        "agreement": agreement,
        "correct": normalise(value) == normalise(gold),
    }


ROWS = [
    r(1, {"g": 1, "c": 1, "o": 1}),  # 1.0, correct
    r(1, {"g": 1, "c": 1, "o": 1}),  # 1.0, correct
    r(1, {"g": 2, "c": 2, "o": 2}),  # 1.0, wrong (a confident error)
    r(1, {"g": 2, "c": 1, "o": 1}),  # 2/3, correct (Gemini overruled)
    r(1, {"g": 2, "c": 2, "o": 1}),  # 2/3, wrong
    r(1, {"g": 1, "c": 1}, failed=["o"]),  # 2/3, correct
    r(1, {"g": 1}, critical=False),  # ignored: not critical
]


def test_reliability_and_ece():
    table = {row["level"]: row for row in reliability(ROWS)}
    assert table[1.0] == {"level": 1.0, "n": 3, "accuracy": pytest.approx(2 / 3), "confidence": 1.0}
    assert table[round(2 / 3, 4)]["n"] == 3
    # ECE = 3/6 * |2/3 - 1| + 3/6 * |2/3 - 2/3| = 1/6
    assert ece(ROWS) == pytest.approx(1 / 6)


def test_catch_and_alarms_at_full_agreement():
    out = catch_and_alarms(ROWS, threshold=1.0)
    assert (out["errors"], out["caught"]) == (2, 1)  # the 2/3 error is caught
    assert (out["correct"], out["alarms"]) == (4, 2)  # two correct 2/3 fields alarm


def test_subset_revotes_with_its_own_denominator():
    gemini = subset_rows(ROWS, ["g"])
    assert [x["correct"] for x in gemini] == [True, True, False, False, False, True]
    pair = subset_rows(ROWS, ["g", "c"])
    assert pair[3]["agreement"] == 0.5
    claude_missing = subset_rows([r(1, {"g": 1}, failed=["c"])], ["c"])
    assert claude_missing[0]["correct"] is False  # a failed call is never correct


def test_calibrate_reports_every_subset():
    report = calibrate(ROWS, models=["g", "c", "o"], threshold=1.0)
    assert set(report["subsets"]) == {"g", "c", "o", "g+c", "g+o", "c+o", "g+c+o"}
    assert report["subsets"]["g"]["accuracy"] == pytest.approx(3 / 6)
    assert report["subsets"]["g+c+o"]["accuracy"] == pytest.approx(4 / 6)
    assert "ece" not in report["subsets"]["g"]
    assert report["ece"] == pytest.approx(1 / 6)
