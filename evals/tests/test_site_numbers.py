import json
import re
from pathlib import Path

import pytest

from claims_evals.site_numbers import REPORTS_URL, build, count, pct, usd, vendors

PAGE = Path(__file__).resolve().parents[2] / "docs/site/index.html"


def write(root: Path, name: str, data: dict) -> None:
    (root / f"{name}.json").write_text(json.dumps(data))


@pytest.fixture
def reports(tmp_path):
    write(
        tmp_path,
        "phase2b-extraction-test",
        {
            "n_claims": 50,
            "critical": {"clean": {"accuracy": 0.996}, "messy": {"accuracy": 1.0}},
            "cost_per_claim_usd": 0.0275,
        },
    )
    write(tmp_path, "phase2b-calibration-test", {"ece": 0.00369})
    write(tmp_path, "phase3-retrieval", {"recall": 1.0})
    write(
        tmp_path,
        "phase3-agent-test",
        {
            "citation_accuracy": 0.98,
            "route_accuracy": 1.0,
            "auto_route_share": 0.26,
            "wrong_auto_routes": 0.0,
            "auto_route_ceiling": 0.34,
            "agent_cost_per_claim_usd": 0.0391,
        },
    )
    s = lambda name, cost, wrong: {  # noqa: E731
        "name": name,
        "models": name.split("+"),
        "cost_per_claim_usd": cost,
        "wrong_at_full_agreement": wrong,
    }
    write(
        tmp_path,
        "phase5-voter-sets-test",
        {
            "sets": [
                s("o", 0.0017, 2),
                s("c", 0.0025, 7),
                s("c+o", 0.0042, 0),
                s("g+c+o", 0.0275, 0),
            ]
        },
    )
    write(
        tmp_path,
        "phase5-business-case",
        {
            "assumptions": {
                "claims_per_year": {"value": 50000.0, "note": "claims"},
                "assisted_minutes_per_claim": {"value": 15.0, "note": "assisted"},
                "build_cost_usd": {"value": 150000.0, "note": "build"},
            },
            "annual": {
                "model_cost_usd": 3330.0,
                "manual_cost_usd": 2250000.0,
                "automated_cost_usd": 615330.0,
                "reviewer_cost_usd": 594000.0,
                "platform_cost_usd": 18000.0,
                "net_saving_usd": 1634670.0,
                "adjuster_hours_saved": 27600.0,
                "reviewer_minutes_per_claim": 11.88,
                "cost_per_claim_manual_usd": 45.0,
                "cost_per_claim_automated_usd": 12.31,
                "payback_months": 1.1,
            },
            "sensitivity": [
                {"auto_route": "target", "assisted_minutes": 15.0, "net_saving_usd": 1900000.0}
            ],
        },
    )
    return tmp_path


def test_every_figure_has_value_display_kind_and_source(reports):
    numbers = build(reports)
    for key, n in numbers.items():
        assert set(n) == {"value", "display", "kind", "source"}, key
        assert n["kind"] in {"measured", "assumed", "derived"}
        if n["kind"] == "measured":
            assert n["source"].startswith(REPORTS_URL)
    assert numbers["auto_route_share"]["display"] == "26%"
    assert numbers["review_share"]["display"] == "74%"
    assert numbers["extraction_accuracy_clean"]["display"] == "99.6%"
    assert numbers["voters_cheapest_safe_name"]["display"] == "c and o"
    assert numbers["voters_single_wrong_full_min"]["value"] == 2
    assert numbers["assume_build_cost_usd"] == {
        "value": 150000.0,
        "display": "$150k",
        "kind": "assumed",
        "source": "build",
    }
    assert numbers["net_saving_year"]["display"] == "$1.63M"
    assert numbers["triage_cost_reduction"]["display"] == "73%"  # 1 - 12.31 / 45
    assert numbers["net_saving_year_at_target"]["display"] == "$1.9M"


def test_formats():
    assert pct(0.26) == "26%" and pct(0.996) == "99.6%"
    assert usd(0.0275) == "$0.0275" and usd(12.31) == "$12.31" and usd(594000) == "$594k"
    assert usd(3330) == "$3,330" and usd(1634670) == "$1.63M" and usd(2_250_000) == "$2.25M"
    assert count(27600) == "27,600"
    assert vendors("claude-haiku-5-5+gpt-6-luna") == "Claude and OpenAI"
    assert vendors("gemini-3.6-flash+claude-haiku-5-5+gpt-6-luna") == "Gemini, Claude and OpenAI"


def test_missing_report_is_named(reports):
    (reports / "phase3-retrieval.json").unlink()
    with pytest.raises(KeyError, match="phase3-retrieval"):
        build(reports)


@pytest.mark.skipif(not PAGE.exists(), reason="page not written yet")
def test_page_references_only_known_numbers():
    numbers = json.loads((PAGE.parent / "numbers.json").read_text())
    keys = set(re.findall(r'data-n="([a-z0-9_]+)"', PAGE.read_text()))
    assert keys, "the page should read its figures from numbers.json"
    assert keys <= set(numbers), sorted(keys - set(numbers))
