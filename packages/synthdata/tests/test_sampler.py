from collections import Counter

import pytest

from claims_core.domain.enums import CoveragePosition, DocType, Route
from synthdata.sampler import (
    FAST_TRACK_MAX_AMOUNT,
    SCENARIO_COUNTS,
    TAX_RATE,
    generate_claims,
    scenario_counts,
)
from synthdata.truth import DocMess, Scenario
from synthdata.vocab import (
    BACKUP_ROOMS,
    DAMAGE_TYPES,
    FLOOD_ROOMS,
    ROOMS,
    STANDING_WATER,
    library_id,
)

CLAIMS = generate_claims(100, seed=7)


def test_generation_is_deterministic_for_a_seed():
    again = generate_claims(100, seed=7)
    assert [c.model_dump_json() for c in again] == [c.model_dump_json() for c in CLAIMS]
    other = generate_claims(100, seed=8)
    assert [c.model_dump_json() for c in other] != [c.model_dump_json() for c in CLAIMS]


def test_scenario_mix_and_stratified_splits():
    assert Counter(c.scenario for c in CLAIMS) == SCENARIO_COUNTS
    for scenario in Scenario:
        splits = Counter(c.split for c in CLAIMS if c.scenario == scenario)
        assert splits["dev"] == splits["test"]
    assert sum(scenario_counts(20).values()) == 20
    assert sum(scenario_counts(7).values()) == 7


def test_documents_are_mutually_consistent():
    for c in CLAIMS:
        loss = c.fnol.date_of_loss
        assert c.fnol.policy_number == c.declarations.policy_number == c.policy.policy_number
        assert loss <= c.fnol.reported_date
        assert loss <= c.plumber_invoice.service_date
        assert loss <= c.mitigation_invoice.start_date <= c.mitigation_invoice.end_date
        assert c.mitigation_invoice.end_date <= c.repair_estimate.estimate_date
        assert loss <= c.adjuster_notes.inspection_date
        in_term = c.policy.term_start <= loss <= c.policy.term_end
        assert in_term == (c.scenario != Scenario.LAPSED_POLICY)
        assert c.adjuster_notes.affected_rooms == c.fnol.affected_rooms
        assert c.adjuster_notes.observed_cause_category == c.plumber_invoice.cause_category


def test_estimate_arithmetic_and_inflation():
    for c in CLAIMS:
        est = c.repair_estimate
        assert sum(i.amount for i in est.line_items) == pytest.approx(est.subtotal, abs=0.01)
        assert est.tax == pytest.approx(round(est.subtotal * TAX_RATE, 2), abs=0.01)
        assert est.subtotal + est.tax == pytest.approx(est.total_amount, abs=0.01)
        base = c.mitigation_invoice.total_amount + c.plumber_invoice.total_amount
        ratio = est.total_amount / base
        if c.scenario == Scenario.INFLATED_ESTIMATE:
            assert ratio > 2.0 and c.supported_estimate_total < est.total_amount
        else:
            assert ratio <= 2.0 and c.supported_estimate_total == est.total_amount


def test_gold_labels_follow_the_scenario_rules():
    for c in CLAIMS:
        cause = c.plumber_invoice.cause_category
        amount = c.claimed_amount
        match c.scenario:
            case Scenario.BURST_PIPE:
                assert cause == "sudden_discharge" and c.gold_coverage == CoveragePosition.COVERED
                fast = amount <= FAST_TRACK_MAX_AMOUNT
                assert c.gold_route == (Route.FAST_TRACK if fast else Route.DESK)
            case Scenario.INFLATED_ESTIMATE:
                assert cause == "sudden_discharge" and c.gold_route == Route.SIU
                assert c.gold_coverage == CoveragePosition.COVERED
            case Scenario.WATER_BACKUP_ENDORSED:
                assert cause == "sewer_backup" and c.declarations.water_backup_sublimit
                within = amount <= c.declarations.water_backup_sublimit
                expected = CoveragePosition.COVERED if within else CoveragePosition.PARTIAL
                assert c.gold_coverage == expected
                assert c.gold_clauses == ("END-WATER-BACKUP",)
                fast = within and amount <= FAST_TRACK_MAX_AMOUNT
                assert c.gold_route == (Route.FAST_TRACK if fast else Route.DESK)
            case Scenario.WATER_BACKUP_UNENDORSED:
                assert cause == "sewer_backup" and c.declarations.water_backup_sublimit is None
                assert c.gold_clauses == ("SEC1-EXCL-WATER",)
            case Scenario.LONG_TERM_SEEPAGE:
                assert cause == "gradual_seepage" and c.plumber_invoice.leak_duration_days >= 14
                assert c.gold_clauses == ("SEC1-EXCL-SEEPAGE",)
            case Scenario.EXTERNAL_FLOOD:
                assert cause == "external_flood" and c.plumber_invoice.leak_duration_days is None
                assert c.gold_clauses == ("SEC1-EXCL-WATER",)
            case Scenario.WEAR_AND_TEAR:
                assert cause == "wear_and_tear" and c.plumber_invoice.leak_duration_days < 14
                assert c.gold_clauses == ("SEC1-EXCL-WEAR",)
            case Scenario.LAPSED_POLICY:
                assert c.gold_clauses == ("COND-POLICY-PERIOD",)
        if c.scenario not in (
            Scenario.BURST_PIPE,
            Scenario.INFLATED_ESTIMATE,
            Scenario.WATER_BACKUP_ENDORSED,
        ):
            assert c.gold_coverage == CoveragePosition.NOT_COVERED
            assert c.gold_route == Route.DESK


def test_photos_follow_rooms_and_are_unique_per_claim():
    valid_ids = {library_id(r, d, v) for r in ROOMS for d in DAMAGE_TYPES for v in (1, 2)}
    for c in CLAIMS:
        assert 1 <= len(c.photos) <= 3
        assert len({p.library_id for p in c.photos}) == len(c.photos)
        for p in c.photos:
            assert p.library_id in valid_ids
            assert p.observation.room in c.fnol.affected_rooms
            assert p.observation.standing_water == STANDING_WATER[p.observation.damage_type]
        if c.scenario in (Scenario.WATER_BACKUP_ENDORSED, Scenario.WATER_BACKUP_UNENDORSED):
            assert set(c.fnol.affected_rooms) <= set(BACKUP_ROOMS)
        if c.scenario == Scenario.EXTERNAL_FLOOD:
            assert set(c.fnol.affected_rooms) <= set(FLOOD_ROOMS)


def test_mess_is_recorded_and_nulls_the_gold_value():
    messy = [c for c in CLAIMS if c.messy]
    assert 30 <= len(messy) <= 70
    assert all(c.mess == {} for c in CLAIMS if not c.messy)
    transforms = Counter(t for c in messy for m in c.mess.values() for t in m.transforms)
    assert transforms["scan"] and transforms["format_variation"] and transforms["missing_field"]
    with_missing = next(
        (c, k, m) for c in messy for k, m in c.mess.items() if m.missing_field is not None
    )
    claim, key, mess = with_missing
    assert claim.gold(key)[mess.missing_field] is None
    assert getattr(claim.canonical(key), mess.missing_field) is not None
    assert claim.doc_mess("photo_1") == DocMess()


def test_document_keys_and_photo_gold():
    c = CLAIMS[0]
    keys = c.document_keys()
    assert [k for k, _ in keys[:6]] == [
        "fnol",
        "declarations",
        "plumber_invoice",
        "mitigation_invoice",
        "repair_estimate",
        "adjuster_notes",
    ]
    assert keys[6] == ("photo_1", DocType.PHOTO)
    assert c.gold("photo_1") == c.photos[0].observation.model_dump(mode="json")


def test_accepted_sets_add_escalation_only_when_mess_removed_a_gate_fact():
    base = next(t for t in CLAIMS if t.gold_route == Route.FAST_TRACK)
    clean = base.model_copy(update={"mess": {}})
    assert clean.accepted_routes() == {Route.FAST_TRACK}
    assert clean.accepted_coverages() == {CoveragePosition.COVERED}

    harmless = base.model_copy(
        update={"mess": {"plumber_invoice": DocMess(missing_field="invoice_number")}}
    )
    assert not harmless.mess_removed_gate_fact()
    assert harmless.accepted_routes() == {Route.FAST_TRACK}

    harmful = base.model_copy(
        update={"mess": {"plumber_invoice": DocMess(missing_field="service_date")}}
    )
    assert harmful.mess_removed_gate_fact()
    assert harmful.accepted_routes() == {Route.FAST_TRACK, Route.DESK}
    assert harmful.accepted_coverages() == {CoveragePosition.COVERED, CoveragePosition.NEEDS_INFO}


def test_dataset_has_claims_with_and_without_gate_facts_removed():
    removed = [t.claim_id for t in CLAIMS if t.mess_removed_gate_fact()]
    assert "CLM-00012" in removed  # the burst claim from the Phase 2a make-up run
    assert 0 < len(removed) < 30
