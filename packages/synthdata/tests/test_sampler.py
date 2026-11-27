from collections import Counter

from claims_core.domain.enums import CoveragePosition, DocType, Route
from synthdata.sampler import FAST_TRACK_MAX_AMOUNT, generate_claims
from synthdata.truth import Scenario


def test_generation_is_deterministic_for_a_seed():
    a = [c.model_dump_json() for c in generate_claims(20, seed=7)]
    b = [c.model_dump_json() for c in generate_claims(20, seed=7)]
    assert a == b
    assert a != [c.model_dump_json() for c in generate_claims(20, seed=8)]


def test_scenario_mix_is_half_burst_quarter_seepage_quarter_flood():
    counts = Counter(c.scenario for c in generate_claims(20, seed=7))
    assert counts == {
        Scenario.BURST_PIPE: 10,
        Scenario.LONG_TERM_SEEPAGE: 5,
        Scenario.EXTERNAL_FLOOD: 5,
    }


def test_documents_are_mutually_consistent():
    for c in generate_claims(20, seed=7):
        assert c.fnol.policy_number == c.declarations.policy_number == c.policy.policy_number
        assert c.policy.term_start <= c.fnol.date_of_loss <= c.policy.term_end
        assert c.fnol.date_of_loss <= c.fnol.reported_date
        assert c.plumber_invoice.service_date >= c.fnol.date_of_loss
        assert c.declarations.coverage_a_limit == float(c.policy.coverage_a_limit)


def test_gold_labels_follow_the_scenario_rules():
    for c in generate_claims(40, seed=3):
        inv = c.plumber_invoice
        if c.scenario == Scenario.BURST_PIPE:
            assert inv.cause_category == "sudden_discharge" and inv.leak_duration_days == 0
            assert c.gold_coverage == CoveragePosition.COVERED
            expected = Route.FAST_TRACK if inv.total_amount <= FAST_TRACK_MAX_AMOUNT else Route.DESK
            assert c.gold_route == expected
            assert "SEC1-PERIL-ACCIDENTAL-DISCHARGE" in c.gold_clauses
        elif c.scenario == Scenario.LONG_TERM_SEEPAGE:
            assert inv.cause_category == "gradual_seepage" and inv.leak_duration_days >= 14
            assert c.gold_coverage == CoveragePosition.NOT_COVERED
            assert c.gold_clauses == ("SEC1-EXCL-SEEPAGE",)
        else:
            assert inv.cause_category == "external_flood" and inv.leak_duration_days is None
            assert c.gold_clauses == ("SEC1-EXCL-WATER",)


def test_doc_truth_returns_the_matching_schema_instance():
    c = generate_claims(1, seed=1)[0]
    assert c.doc_truth(DocType.PLUMBER_INVOICE) is c.plumber_invoice
