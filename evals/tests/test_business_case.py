import json
import re
from pathlib import Path

import pytest
import yaml

from claims_evals.business_case import (
    ASSUMPTIONS,
    annual,
    build,
    load_assumptions,
    load_measured,
    to_markdown,
)

M = {"extraction_cost_per_claim_usd": 0.03, "agent_cost_per_claim_usd": 0.04}
A = {
    "claims_per_year": 10_000,
    "manual_minutes_per_claim": 45,
    "assisted_minutes_per_claim": 15,
    "auto_route_minutes_per_claim": 3,
    "adjuster_cost_per_hour_usd": 60,
    "platform_cost_per_month_usd": 1_000,
    "build_cost_usd": 120_000,
}


def write_reports(root: Path) -> None:
    (root / "phase2b-extraction-test.json").write_text(json.dumps({"cost_per_claim_usd": 0.03}))
    (root / "phase3-agent-test.json").write_text(
        json.dumps(
            {
                "agent_cost_per_claim_usd": 0.04,
                "auto_route_share": 0.25,
                "auto_route_ceiling": 0.34,
                "wrong_auto_routes": 0.0,
            }
        )
    )


def write_assumptions(path: Path, **overrides) -> Path:
    data = {k: {"value": overrides.get(k, A[k]), "note": f"note for {k}"} for k in ASSUMPTIONS}
    path.write_text(yaml.safe_dump(data))
    return path


def test_annual_hand_checked():
    y = annual(M, A, auto_share=0.25, assisted_minutes=15)
    assert y["manual_cost_usd"] == 450_000  # 10,000 x 45 min at $60/h
    assert y["model_cost_usd"] == pytest.approx(700)
    assert y["platform_cost_usd"] == 12_000
    assert y["reviewer_minutes_per_claim"] == 12  # 0.25 x 3 + 0.75 x 15
    assert y["reviewer_cost_usd"] == pytest.approx(120_000)
    assert y["automated_cost_usd"] == pytest.approx(132_700)
    assert y["net_saving_usd"] == pytest.approx(317_300)
    assert y["adjuster_hours_saved"] == pytest.approx(5_500)
    assert y["cost_per_claim_manual_usd"] == 45
    assert y["cost_per_claim_automated_usd"] == pytest.approx(13.27)
    assert y["payback_months"] == pytest.approx(4.54)


def test_no_payback_when_saving_is_negative():
    y = annual(M, {**A, "manual_minutes_per_claim": 5}, auto_share=0.25, assisted_minutes=15)
    assert y["net_saving_usd"] < 0 and y["payback_months"] is None


def test_every_input_has_a_source(tmp_path):
    write_reports(tmp_path)
    report = build(
        load_measured(tmp_path), load_assumptions(write_assumptions(tmp_path / "a.yaml"))
    )
    assert report["measured"]["auto_route_share"] == {
        "value": 0.25,
        "source": "phase3-agent-test.auto_route_share",
    }
    assert all(v["note"] for v in report["assumptions"].values())
    assert report["annual"]["net_saving_usd"] == pytest.approx(317_300)
    md = to_markdown(report)
    assert "`phase2b-extraction-test.cost_per_claim_usd`" in md
    assert re.search(r"\d{4}-\d{2}-\d{2}", md) is None


def test_missing_report_key_names_it(tmp_path):
    write_reports(tmp_path)
    (tmp_path / "phase3-agent-test.json").write_text(json.dumps({"auto_route_share": 0.2}))
    with pytest.raises(KeyError, match="phase3-agent-test"):
        load_measured(tmp_path)


def test_missing_assumption_is_named(tmp_path):
    path = tmp_path / "a.yaml"
    path.write_text(yaml.safe_dump({"claims_per_year": {"value": 1, "note": "n"}}))
    with pytest.raises(KeyError, match="build_cost_usd"):
        load_assumptions(path)


def test_sensitivity_grid(tmp_path):
    write_reports(tmp_path)
    report = build(
        load_measured(tmp_path), load_assumptions(write_assumptions(tmp_path / "a.yaml"))
    )
    grid = report["sensitivity"]
    assert len(grid) == 9
    assert [g["auto_route_share"] for g in grid[::3]] == [0.25, 0.34, 0.5]
    assert [g["assisted_minutes"] for g in grid[:3]] == [10, 15, 20]
    at_15 = [g["net_saving_usd"] for g in grid if g["assisted_minutes"] == 15]
    assert at_15 == sorted(at_15)  # more auto-routing saves more
