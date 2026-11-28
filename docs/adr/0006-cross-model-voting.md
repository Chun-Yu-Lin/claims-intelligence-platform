# ADR 0006: Vote across three model families instead of repeating one model

- **Status:** Accepted
- **Spec decision:** Phase 2b spec §2 (the confidence signal behind the straight-through gate)

## Context
Phase 2a gated straight-through on self-agreement: three Gemini runs per document, and every
gate-critical field had to agree 3/3. The 2a results showed that this signal barely separates
right from wrong:
- About 990 of roughly 1,000 critical fields per split had agreement 1.0.
- 15 of the 22 critical-field errors across dev and test also had agreement 1.0. The model repeated
  the same mistake on every run, mostly reading wet-looking "water stain" photos as standing water.

ECE was about 0.01 and passed its ≤0.05 target only because accuracy was 99%. Repeat runs of one
model share its blind spots, so the gate let confident errors through.

## Options considered
1. Keep Gemini x3 and add one Claude run as a fourth vote. Claude can lower agreement, but three
   Gemini votes always decide the value.
2. Add Claude as a rule check that flags any disagreement. No schema change, but no confidence score
   to calibrate, and ECE would still be measured on self-agreement.
3. A calibrated confidence table over (self-agreement, cross-model match). One more fitted artefact
   to keep in step with the models.
4. One run each from three model families (Gemini, Claude, OpenAI), majority vote.

## Decision
Option 4. Each document gets one run from `gemini-3.6-flash`, `claude-haiku-5-5` and `gpt-6-luna`
behind the existing `LLMClient` port, routed by model name.
- Agreement = the majority count divided by the **planned** runs (3), so 1.0, 0.67 or 0.33.
- A failed call is a disagreeing vote. It stays in the denominator, so an outage at one provider
  sends claims to review and never lets a field through on two votes. A failed run is not saved,
  so a retry calls the model again. If every model fails on a document, the claim fails and is
  retried.
- With no majority, the first successful run in plan order (Gemini first) supplies the value.
- Gemini keeps temperature 1.0 explicitly (its default) and `run_index=1`, so its Phase 2a
  recordings replay unchanged. Claude and OpenAI use their provider defaults.

## Consequences
- Measured on the held-out test split (`evals/reports/phase2b-calibration-test.md`): all 976
  fields with 3/3 agreement are correct, ECE is 0.0037, and the 1.0 gate catches both remaining
  errors while flagging 15 of 991 correct fields (1.5%). Gemini alone has 10 errors on the same
  fields.
- A majority can overrule a correct Gemini value. The calibration report measures this by
  re-voting every subset of models. On test the three-way majority (99.8%) matches the best single
  model (`gpt-6-luna`), beats Gemini alone (99.0%) and every pair, and is the only setup whose
  agreement exposes all of its errors.
- Extraction cost fell from about $0.07 to about $0.03 per claim, because two cheap models replace
  two Gemini repeats.
- Three API keys and three SDKs. Each adapter turns provider structured output into the same
  JSON, and the Claude and OpenAI strict modes need a schema transform (`strict_schema`) that never
  touches the schema in the cassette key.
- Current Anthropic API versions reject `temperature`, so the Claude adapter refuses an explicit
  temperature rather than sending one.
