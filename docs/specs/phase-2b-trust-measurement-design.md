# Phase 2b: Trust Measurement

- **Status:** Implemented
- **Builds on:** [`claims-platform-domain-architecture-design.md`](claims-platform-domain-architecture-design.md) (the domain spec) and [`phase-2a-messy-data-design.md`](phase-2a-messy-data-design.md).
- **Scope:** the second half of domain-spec Phase 2. That means cross-model extraction, calibration, data-justified routing thresholds, the agent route-and-coverage eval, 5-run consistency, and the open Phase 1 run fixes.

## Why the confidence signal changes

Phase 2a gated straight-through on **self-agreement**: three Gemini runs per document, with `min_agreement = 1.0`. The 2a results show this signal barely separates right from wrong:

- About 990 of roughly 1,000 critical fields per split have agreement 1.0.
- Of the 22 critical-field errors across dev and test, **15 have agreement 1.0**. The model repeats the same mistake on every run, mostly on the wet-looking `water_stain` photos.
- ECE would come out at about 0.01 and "pass" the ≤0.05 target. That's only because accuracy is 99%, not because confidence tracks correctness.

Repeat runs of one model share its blind spots. Phase 2b replaces them with **one run from each of three model families**, so a confident error needs at least two independent models to make it. Calibration is then reported with **error catch** and **false alarms**, not ECE alone.

---

## 1. Goals

1. Extraction votes across **Gemini, Claude and OpenAI**, one run each, behind the existing `LLMClient` port.
2. A **calibration report** shows how well agreement predicts correctness, and what each added model contributes.
3. **Routing thresholds** (`min_agreement` and the `estimate_supported` ratio) are chosen from dev data against the domain-spec targets.
4. An **agent eval** measures route and coverage accuracy, auto-route share, wrong auto-routes and 5-run consistency, against gold labels that account for mess.
5. The Phase 1 findings are closed: agent call timeout and retry, and null handling in the gates.
6. The held-out test split is run **once** with the chosen thresholds, and the results go in the README.

**Non-goals:**
- an LLM narrative sense check;
- a dataset of conflicting values across documents;
- showing per-model votes in the UI;
- cassettes that replay across platforms (Phase 7, ADR 0004);
- the fraud model and the risk gate (Phase 5).

## 2. Cross-model extraction

### 2.1 Models

| Provider | Model | Temperature | Notes |
|---|---|---|---|
| Google | `gemini-3.6-flash` | `1.0` (explicit) | Unchanged from 2a. Its default is 1.0, so the explicit value changes no behaviour and keeps the 2a cassette keys valid |
| Anthropic | `claude-haiku-5-5` | provider default | |
| OpenAI | `gpt-6-luna` | provider default | Newest small tier, $0.10 / $0.50 per million tokens. Image and PDF input support is confirmed from the model docs during planning |

Photos keep using the same models. The extraction prompts (`extract-v2`) and JSON schemas don't change.

### 2.2 Adapters

- New adapters:
  - `adapters/claude.py`: `ClaudeLLMClient` on the `anthropic` SDK. PDFs go as document blocks and photos as image blocks, with JSON output constrained by the request's JSON schema.
  - `adapters/openai.py`: `OpenAILLMClient` on the `openai` SDK (Responses API). PDFs and photos go as file and image inputs. Structured output uses strict mode, which needs a schema transform: every property listed in `required`, optional values written as `type` unions with `"null"`, and `additionalProperties: false` on every object.
- `adapters/routing.py`: `RoutingLLMClient` sends each request to the adapter matching the model prefix (`gemini-`, `claude-`, `gpt-`). An unknown prefix raises.
- The cassette adapter wraps the router unchanged.
- `LLMRequest.temperature` becomes `float | None`. `None` means the request leaves the parameter out.
- Every adapter takes an explicit per-call timeout and SDK-level retries (`extraction_timeout_s`, `extraction_max_retries`).
- Cost settings become a per-model price table.

### 2.3 Voting

- A new setting `extraction_models` lists the model plans (model, optional temperature). The default is the three models in §2.1, one run each.
- The worker runs every document × model plan in the existing thread pool. Gemini runs with `run_index=1`, so the 2a run-1 recordings replay.
- `aggregate_document_runs` votes across all runs:
  - agreement = majority count ÷ **planned** runs (3), giving 1.0, 0.67 or 0.33;
  - with no majority, the value from the first successful run in plan order (Gemini first) is kept, with agreement 0.33;
  - **a failed call counts as a disagreeing vote**. It stays in the denominator and never helps a field pass. An outage at one provider sends claims to human review and never lets them through on two votes.
  - a failed run is not saved, so a later retry calls the model again.
  - if **every** run of a document fails, that's an outage, not a disagreement. The claim fails and is retried, as in Phase 1.
- `ExtractionRun` already records the model, so no migration is needed.

### 2.4 Null handling

- `NULLABLE_BY_DESIGN` is replaced by `NULLABLE_KEYS` in `trust/schemas.py`: `declarations.water_backup_sublimit` and `plumber_invoice.leak_duration_days`. It's a Python constant, not schema metadata, because anything added to the JSON schema is sent to the model and changes every cassette key.
- `GATE_CRITICAL_KEYS` goes back to "critical keys minus photo keys".
- In the gate, a null on a key in `NULLABLE_KEYS` is treated like any other value: it passes if its agreement ≥ `min_agreement`. A null on any other gate-critical key blocks.

## 3. Gold labels that account for mess

`TruthClaim` gains `accepted_routes()` and `accepted_coverages()`:

- If the mess plan's `missing_field` removed a gate-critical key from any document, escalation is also correct:
  - routes accepted: `{gold_route, DESK}`;
  - coverages accepted: `{gold_coverage, NEEDS_INFO}`.
- Otherwise each returns only the gold value.

A straight-through route on a claim whose gold is not FAST_TRACK is always wrong. The dataset is unchanged, so v2 stays byte-identical.

## 4. Evals

All evals live in `evals/src/claims_evals/` and follow ADR 0005: recordings or results are committed, and the reports regenerate offline for free.

### 4.1 Extraction, re-recorded with three models

- `make eval-dev-record` and `make eval-test-record` replay Gemini from the 2a cassettes and record only the Claude and OpenAI calls.
- Each row of `fields.jsonl` gains `votes`, a map from model to value, so any subset of models can be scored later without new calls.
- The extraction report and the README numbers are re-reported for the three-model majority value.
- Recording test does not count as using it. No threshold is chosen from test.

### 4.2 Calibration (`calibration.py`)

Computed from `fields.jsonl`, over critical fields:

- a reliability table per agreement level, with count, accuracy and confidence;
- **ECE** against the ≤0.05 target;
- **error catch:** the share of wrong fields with agreement below the gate threshold;
- **false alarms:** the share of correct fields below it.

**Model comparison**, from the stored votes:
- each model alone (accuracy only);
- each pair (agreement 1.0 or 0.5);
- all three.

This shows which model adds the most and whether the majority beats Gemini alone. If the trio's accuracy is below Gemini alone, the report says so.

### 4.3 Agent eval (`agent.py`)

**Harness.**
1. A testcontainer Postgres is migrated and the split is ingested.
2. The trust worker runs in-process with the cassette LLM in replay mode, so fields and checks are seeded for free.
3. The gateway (FastAPI and MCP) runs on a local uvicorn thread.
4. The real ADK agent (`agent-v2`) runs against it with **live Gemini**.

**Each run.** The claim is reset to `CHECKED` (its recommendation and decision are removed), the agent reviews it, and one row is appended to `evals/results/agent/<split>/<agent_prompt_version>/runs.jsonl`. The row holds the claim, the run number, route, coverage, cited clauses, gate results, final status and whether the claim escalated.

**Metrics:**

| Metric | Definition | Target |
|---|---|---|
| Route accuracy | route ∈ `accepted_routes()` | |
| Coverage accuracy | coverage ∈ `accepted_coverages()` | |
| Auto-route share | share of claims that end `STRAIGHT_THROUGH`, shown next to the dataset ceiling (share of claims whose gold route is FAST_TRACK) and the auto-route recall (straight-through ÷ gold FAST_TRACK) | ≥50% (see note) |
| Wrong auto-routes | share of straight-through claims whose gold route is not FAST_TRACK or whose gold coverage is not COVERED | ≤2% |
| Consistency (test, 5 runs) | share of claims with identical route and coverage across all 5 runs | ≥95% |
| Agreement with gold (test, 5 runs) | share of claims whose 5-run majority route and coverage are both accepted | ≥90% |

The report also counts escalations and slices by scenario.

**Note on the ≥50% target.** The v2 dataset is stratified by scenario, not sampled the way a freeze surge would be. Only 36 of its 100 claims have FAST_TRACK gold, so no routing policy can auto-route more than 36%. The report shows the raw share against the 50% target alongside the ceiling and the recall, and the README explains the gap instead of calling it a miss.

### 4.4 Threshold sweep (`thresholds.py`), dev only

- **Agreement.**
  - Dev gets one agent run per claim.
  - The gates are deterministic, so they're recomputed offline from the recorded fields, checks and recommendations, for each `min_agreement ∈ {1.0, 2/3}`. The gate compares with a small tolerance so 2/3 matches exactly.
  - The pick is the configuration with the **highest auto-route share and wrong auto-routes ≤2%**.
  - The report shows the whole trade-off table.
- **Estimate ratio.**
  - Treated as a classifier separating `inflated_estimate` claims from all others on dev's extracted amounts.
  - The pick is the ratio with zero misses and the widest margin, and the report shows the ratio distribution per scenario.
- **Amount: not swept.** The generator sets gold FAST_TRACK using the 10,000 USD limit: every FAST_TRACK claim is under 9,500 and every covered DESK burst is over 10,600. Tuning `max_amount` against that gold would just recover the number the gold was built from. So it stays at 10,000 USD as a business rule, and the README says so.
- The chosen values replace the 2a placeholders in `GateConfig` and in `rule.estimate_supported`, with the sweep report as their justification.

### 4.5 The test run

After the thresholds are fixed:
1. replay the test extraction;
2. run the calibration report on test;
3. run the agent eval on test with 5 runs per claim.

This happens **once**. The numbers go in the README whatever they are, and any miss becomes a finding for the next phase.

## 5. Agent robustness

- The agent's model becomes an ADK `Gemini(model=..., retry_options=HttpRetryOptions(...))` with a per-request HTTP timeout, so transient 429 and 5xx errors are retried with backoff.
- The outer `asyncio.wait_for` and the fail-closed escalation stay as the backstop.
- New settings: `agent_llm_timeout_s` and `agent_llm_max_retries`.

## 6. Configuration and running

- `.env.example` gains `ANTHROPIC_API_KEY`, `OPENAI_API_KEY` and the per-model prices.
- Compose passes both keys to the trust worker.
- `make up` runs three-model extraction.
- **CI needs no API keys.** Unit tests use fakes, and the evals replay from cassettes and recorded results.
- New Make targets:
  - `eval-calibration`;
  - `eval-agent-dev-record`;
  - `eval-thresholds`;
  - `eval-agent-test-record`;
  - `eval-reports`, which regenerates every report offline.

## 7. Testing

- **Adapters:** each one's request mapping is unit-tested against a stubbed SDK client: document and image parts, the schema, temperature left out when `None`, and the timeout. The OpenAI strict-schema transform is tested on every extraction schema.
- **Router:** each prefix goes to the right adapter, and an unknown prefix raises.
- **Voting:** unanimous, 2–1, a three-way split (Gemini wins), a split where Gemini's call failed (Claude wins), and a failed call (counted as disagreeing, denominator still 3).
- **Gates:** a nullable null with full agreement passes; a non-nullable null blocks; a nullable null with weak agreement blocks.
- **Gold:** `accepted_routes()` and `accepted_coverages()` with and without a gate-critical `missing_field`.
- **Calibration:** ECE, error catch, false alarms and the model subsets, all on a hand-built `fields.jsonl` with known answers.
- **Threshold sweep:** the selection rule on a synthetic grid, including the case where no configuration meets ≤2%, which is reported rather than hidden.
- **Agent eval:** the scoring and consistency maths on fixture rows. The harness itself is checked by a dev smoke run.
- **Agent retry:** the retry options and timeout are wired into the ADK model.

## 8. Budget

| Item | Calls | Estimate |
|---|---|---|
| Claude and OpenAI extraction, dev and test | ~640 documents × 2 models | under $10 |
| Agent eval: dev ×1, test ×5, `make up` 20 | ~320 agent runs | under $10 |

The reports show the measured cost per claim against the ≤$1.50 target.

## 9. Decisions (ADRs)

- **ADR 0006: cross-model voting replaces self-consistency.** The 2a evidence (confident errors repeated across runs) and the choice of one run per model family over repeated runs of one model. It also records the trade-off that a majority can overrule a correct Gemini value, which the calibration report measures.
- **Domain spec:** the Phase 2b row drops the LLM sense check and names cross-model voting instead.

## 10. Done when

1. The dev threshold sweep has chosen `min_agreement` and the estimate ratio, and its report shows the trade-off table. `max_amount` stays at 10,000 USD as a business rule.
2. The test split has been run **once** with those values, with every number recorded in the README:
   - extraction ≥95% on clean and ≥90% on messy;
   - ECE ≤0.05;
   - auto-route share ≥50%, wrong auto-routes ≤2%;
   - consistency ≥95% identical, ≥90% agreement with gold;
   - cost ≤$1.50 per claim.
3. Replay regenerates every report byte for byte, offline.
4. `make up` takes 20 v2 claims end to end with three-model extraction, and none is left in `CHECKED`.
5. `make lint && make test && make ui-test` pass, and CI is green.
