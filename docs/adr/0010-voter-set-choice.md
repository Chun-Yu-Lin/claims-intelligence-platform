# ADR 0010: Which extraction voters to keep

- **Status:** Accepted
- **Spec decision:** Phase 5 spec §2 (voter-set experiment); revisits the cost side of ADR 0006

## Context
ADR 0006 replaced repeated Gemini runs with one vote each from `gemini-3.6-flash`,
`claude-haiku-5-5` and `gpt-6-luna`. That removed the confident errors, but it never asked what
each voter adds for its cost. The Phase 5 experiment re-votes the stored votes for all seven voter
sets. It reports
[`phase5-voter-sets-dev.md`](../../evals/reports/phase5-voter-sets-dev.md) and
[`phase5-voter-sets-test.md`](../../evals/reports/phase5-voter-sets-test.md).

The decision is read on dev and confirmed on test. The key measure is **wrong at full
agreement**: errors that every voter in the set agreed on, which the straight-through gate can't
catch.

| Voters | Cost/claim | Wrong at full agreement (dev / test) | Gate pass (test) |
|---|---|---|---|
| `gpt-6-luna` alone | $0.0017 | 2 / 2 | 100.0% |
| `claude-haiku-5-5` alone | $0.0025 | 5 / 7 | 100.0% |
| `claude-haiku-5-5` + `gpt-6-luna` | $0.0042 | 0 / 0 | 99.1% |
| `gemini-3.6-flash` alone | $0.0235 | 7 / 10 | 100.0% |
| all three (current) | $0.0275 | 0 / 0 | 98.3% |

- Gemini is about 85% of the extraction cost, mostly from output tokens: about 660 per call in
  the recordings, against 130–160 for the other two. On its own it also makes the most errors.
- The Claude + OpenAI pair lets through no confident errors on either split, which matches all
  three. It also sends fewer correct fields to review: a 99.1% gate pass against 98.3%.
- All three voting has slightly higher raw accuracy (99.6% clean / 100% messy on test, against
  99.2% / 99.4%). But at a 1.0 agreement gate, raw accuracy only matters for fields that go to a
  person anyway.

## Options considered
1. **Keep all three voters.** The measured setup: no confident errors, $0.0275 per claim.
2. **Move to Claude + OpenAI.** Same confident-error count, about 85% cheaper extraction, and a
   slightly higher gate pass share.
3. **One model, `gpt-6-luna`.** Cheapest, but a lone model always agrees with itself, so its 2
   errors per split would go straight through.

## Decision
Option 2 is the set the evidence supports, and it is the recommended production default.
Switching the default is a separate follow-up and isn't done in this phase. It changes the
recorded configuration that the agent and calibration reports were measured on, so those reports
would need regenerating and the gate re-checking with two voters.

## Consequences
- Extraction cost per claim would drop from about $0.0275 to $0.0042. The total model cost per
  claim is dominated by the agent review (about $0.039), so it would fall by about a third, not
  by 85%.
- A two-voter gate means any disagreement sends the field to review, with no majority to fall back
  on. The higher measured gate pass share shows that this costs nothing on this dataset.
- 100 synthetic claims is a small sample. The voters stay configurable through the `extraction_models` setting,
  and the experiment is free to rerun on new recordings.
