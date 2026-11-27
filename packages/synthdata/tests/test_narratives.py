import json

import pytest

from claims_core.adapters.fake_llm import FakeLLMClient
from synthdata.narratives import (
    SLOTS,
    NarrativeRejected,
    StaleNarratives,
    attach_narratives,
    check_narrative,
    load_narratives,
    narrative_specs,
    save_narratives,
    template_narrative,
    write_narrative,
)
from synthdata.sampler import generate_claims
from synthdata.truth import Scenario

CLAIMS = generate_claims(100, seed=7)


def spec_for(scenario, slot="plumber_invoice"):
    claim = next(c for c in CLAIMS if c.scenario == scenario)
    return narrative_specs(claim)[slot]


def test_every_claim_has_all_slots_and_template_text_passes_the_guard():
    for claim in CLAIMS:
        specs = narrative_specs(claim)
        assert set(specs) == set(SLOTS)
        for spec in specs.values():
            assert check_narrative(spec, template_narrative(spec)) == []


def test_guard_rejects_missing_forbidden_and_wrong_durations():
    seepage = spec_for(Scenario.LONG_TERM_SEEPAGE)
    days = seepage.leak_days
    good = template_narrative(seepage)
    assert check_narrative(seepage, good) == []
    assert check_narrative(seepage, good.replace(f"{days} days", f"{days + 3} days"))
    assert check_narrative(seepage, good + " The pipe burst.")  # contradicting cause word
    assert check_narrative(seepage, "Replaced a fitting.")  # required facts missing
    burst = spec_for(Scenario.BURST_PIPE)
    assert check_narrative(burst, template_narrative(burst) + " It leaked for 3 days.")


def test_adjuster_notes_require_the_inspection_date_in_any_format():
    claim = next(c for c in CLAIMS if c.scenario == Scenario.BURST_PIPE)
    spec = narrative_specs(claim)["adjuster_notes"]
    d = claim.adjuster_notes.inspection_date
    base = template_narrative(spec)
    assert check_narrative(spec, base) == []
    for printed in (d.isoformat(), f"{d:%m/%d/%Y}", f"{d:%b} {d.day}, {d.year}"):
        text = base.replace(next(a for a in spec.required[1] if a in base), printed)
        assert check_narrative(spec, text) == []


def test_write_narrative_retries_then_gives_up():
    spec = spec_for(Scenario.BURST_PIPE)
    good = json.dumps({"text": template_narrative(spec)})
    outputs = ["not json", json.dumps({"text": "Fixed a pipe."}), good]
    llm = FakeLLMClient(lambda req: outputs.pop(0))
    assert write_narrative(llm, spec, model="m") == template_narrative(spec)
    assert len(llm.requests) == 3
    assert "rejected" in llm.requests[2].prompt
    assert llm.requests[0].document == b"" and llm.requests[0].mime_type == "text/plain"

    always_bad = FakeLLMClient(lambda req: json.dumps({"text": "Fixed a pipe."}))
    with pytest.raises(NarrativeRejected):
        write_narrative(always_bad, spec, model="m")


def test_attach_uses_store_and_detects_stale_rows(tmp_path):
    claim = CLAIMS[0]
    specs = narrative_specs(claim)
    rows = [
        {
            "claim_id": claim.claim_id,
            "slot": s,
            "spec_hash": spec.hash,
            "text": template_narrative(spec),
        }
        for s, spec in specs.items()
    ]
    path = tmp_path / "narratives.jsonl"
    save_narratives(path, rows)
    store = load_narratives(path)
    attached = attach_narratives(claim, store)
    assert set(attached.narratives) == set(SLOTS)
    assert (
        attached.mitigation_invoice.cause_description == attached.narratives["mitigation_invoice"]
    )

    stale = {k: {**v, "spec_hash": "0" * 16} for k, v in store.items()}
    with pytest.raises(StaleNarratives, match="synth-narratives"):
        attach_narratives(claim, stale)
    assert attach_narratives(claim, None).narratives["plumber_invoice"]
