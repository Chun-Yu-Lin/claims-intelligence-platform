# ADR 0005: Run the extraction eval in-process over committed cassettes

- **Status:** Accepted
- **Spec decision:** Phase 2a spec §8 (supports Module 5 and the Phase 4 CI gate)

## Context
Phase 1 scored extraction from Postgres after the whole stack processed the claims. With 100
claims x 9 documents x 3 runs, that means a slow, paid pipeline run for every change to a scorer
or report, and the eval cannot run without the stack.

## Options considered
1. Score from the running stack (Phase 1): measures exactly what production runs, but every
   rerun is slow and costs money.
2. Run the extractor in-process through a record/replay cassette client, writing per-field rows.
3. Both, with a shared scorer: most flexible, two code paths to keep in sync.

## Decision
Option 2. `eval-extraction` calls the same `extract_document` and `aggregate_document_runs` the
trust worker uses, through `CassetteLLMClient`. Record mode pays only for calls not yet recorded;
replay mode is free, offline and deterministic.

## Consequences
- Scorer and report changes are free to iterate on; only a prompt or model change costs money
  (the cassette key includes both).
- `evals/results/.../fields.jsonl` (agreement vs correctness per field) is the input to Phase 2b's
  calibration work.
- The worker's database path is not exercised by the eval; `make up` and the integration tests
  cover it.
- Cassettes are committed (about 2,700 small JSON files for both splits).
