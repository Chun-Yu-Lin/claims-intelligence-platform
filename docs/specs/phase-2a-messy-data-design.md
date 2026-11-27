# Phase 2a: Realistic Claim Data and Messy-Document Extraction

- **Status:** Draft for review
- **Builds on:** [`claims-platform-domain-architecture-design.md`](claims-platform-domain-architecture-design.md) (the domain spec) and the Phase 1 thin slice.
- **Scope:** Phase 2 of the domain spec, split in two:
  - **2a (this document):** realistic data. All document types, photos, mess transforms, LLM-written narratives, more rule checks, and accuracy measured on messy documents.
  - **2b (later spec):** trust measurement. A second model, the LLM sense check, calibration, data-justified thresholds, consistency and agent evals, and the Phase 1 run fixes.

Calibration only means something once extraction can be wrong, so the realistic data comes first.

---

## 1. Goals

1. A **100-claim** synthetic dataset covering **8 scenarios**, with exact gold labels and a recorded, controlled amount of mess.
2. The trust layer extracts and checks **all six document types plus photos**.
3. A **reproducible, cheap-to-rerun extraction eval** reports accuracy on clean vs messy documents against the domain spec targets (≥95% clean, ≥90% messy) on a held-out split.
4. `make up` still runs the whole slice with one command, now on v2 claims.

**Non-goals (2b or later):**
- a second model adapter and the LLM sense check;
- calibration (ECE) and threshold tuning;
- 5-run consistency;
- agent route and coverage evals;
- conflicting values across documents;
- evidence highlighting in the UI (Phase 6).

## 2. Dataset

### 2.1 Size and splits

- **100 claims:** 50 dev and 50 test, stratified so each split has the same scenario mix.
- **Dev** is used for all development iteration.
- **Test** is run **once**, at the end of 2a. Its numbers go in the README. It stays held out for 2b's threshold work.

### 2.2 Scenarios and gold labels

| Scenario | Count | Gold coverage | Gold route | Gold clauses |
|---|---|---|---|---|
| `burst_pipe` | 30 | COVERED | FAST_TRACK if amount ≤ $10,000, else DESK | `SEC1-COV-A`, `SEC1-PERIL-ACCIDENTAL-DISCHARGE` |
| `inflated_estimate` | 14 | COVERED (a genuine burst underneath) | SIU | `SEC1-COV-A`, `SEC1-PERIL-ACCIDENTAL-DISCHARGE` |
| `water_backup_endorsed` | 10 | COVERED if amount ≤ sublimit, else PARTIAL | FAST_TRACK if COVERED and ≤ $10,000, else DESK | `END-WATER-BACKUP` |
| `water_backup_unendorsed` | 4 | NOT_COVERED | DESK | `SEC1-EXCL-WATER` |
| `long_term_seepage` | 12 | NOT_COVERED | DESK | `SEC1-EXCL-SEEPAGE` |
| `external_flood` | 10 | NOT_COVERED | DESK | `SEC1-EXCL-WATER` |
| `wear_and_tear` | 10 | NOT_COVERED | DESK | `SEC1-EXCL-WEAR` |
| `lapsed_policy` | 10 | NOT_COVERED | DESK | `COND-POLICY-PERIOD` |

- "Amount" means the claimed amount: the mitigation invoice total, plus the plumber invoice total, plus the repair-estimate total. This is what the amount gate sees (§3.6).
- In every scenario except `inflated_estimate`, the claimed amount equals the supported loss.
- In `inflated_estimate`, the printed repair estimate is 2.5–4× the supported value.
- `lapsed_policy` puts the date of loss 5–60 days outside the policy term, either before it starts or after it ends.

### 2.3 Documents per packet

Every packet has six documents and 1–3 photos.

| `DocType` | Content | New in 2a |
|---|---|---|
| `fnol` | As in Phase 1 | — |
| `declarations` | Adds endorsements with sublimits, e.g. "HO 04 95 Water Back-up and Sump Discharge, $10,000" | Endorsement block |
| `plumber_invoice` | Cause narratives for backup and wear-and-tear | New causes |
| `mitigation_invoice` | Vendor, invoice number, drying start and end dates, line items, cause description, total | Yes |
| `repair_estimate` | Xactimate-style lines (quantity × unit price = amount), subtotal, tax, total | Yes |
| `adjuster_notes` | Free text from the field or desk adjuster: inspection date, what was observed | Yes |
| `photo` (1–3) | Images from the photo library (§2.6) | Yes |

`Policy` gains `water_backup_sublimit: Decimal | None`. This needs migration `0003`, which adds a nullable column to `policies`.

### 2.4 Mess transforms

- 50% of packets are **clean** and 50% are **messy**.
- In a messy packet, each non-photo document independently gets each transform with this probability:

| Transform | p | What it does |
|---|---|---|
| `scan` | 0.3 | Rasterise each page (pypdfium2) and apply a rotation of ±0–2.5°, Gaussian blur, noise and JPEG compression (Pillow). Rewrap as an **image-only PDF** with no text layer. |
| `format_variation` | 0.5 | Print the same values in different styles. Dates: `Feb 15, 2026`, `2026-02-15`, `15 February 2026` (day-first is always written out, because `05/02/2026` would be ambiguous). Amounts: `$1,234.50`, `1234.5 USD`. Policy numbers: with spaces or dashes. The gold value doesn't change. |
| `missing_field` | 0.2 | Omit one extractable field from the document. That document's gold value for the field becomes `null`. |

- Every applied transform is recorded per document in the truth, as `mess: list[str]`.
- All randomness is seeded from the claim's seed.

### 2.5 Free text: LLM with a fact guard

- **What's written:** the adjuster notes, and the cause narratives on the plumber invoice, mitigation invoice and repair estimate. Gemini writes each one, conditioned on the truth.
- **The fact guard:** a deterministic check that each required fact is present, and that no contradicting value appears. Examples of required facts: the leak duration in days, the cause keyword, the date of loss in any accepted format. A text that fails is regenerated, up to 3 attempts. If all 3 fail, the generator stops with an error.
- **When it runs:** once, through `synth-narratives`, which needs an API key. Output goes to the committed `packages/synthdata/data/narratives.jsonl`, keyed by claim id and text slot.

### 2.6 Photo library

- **How it's built:** `synth-photos` generates 48 images once with a Gemini image model (6 rooms × 4 damage types × 2 camera angles). Each prompt specifies its labels:
  - room: kitchen, main bathroom, laundry room, basement, hallway or primary bedroom;
  - damage type: `water_stain | standing_water | mold | sewage`;
  - standing water: yes or no.
- **Storage:** committed under `packages/synthdata/data/photos/` as JPEGs of about 100 KB each, with a `labels.jsonl` index.
- **Use:** each claim samples its photos from the library by its truth labels, and the photos' rooms come from the FNOL's affected rooms.

### 2.7 Reproducibility

- **The rule:** `make synth` must regenerate the dataset **byte for byte**, because cassette keys include each document's SHA-256 hash. To make that hold:
  - PDF metadata (creation and modification dates, producer) is fixed;
  - scan transforms are seeded;
  - narratives and photos are read from committed files.
- **What's committed and what isn't:** `data/` stays gitignored, and anyone can rebuild it.
- **The guard:** a test regenerates a few packets and compares their hashes.

## 3. Trust layer

### 3.1 Extraction schemas

These live in `claims_core.trust.schemas`. Every field is optional, and every enum is a `Literal`, so the schemas contain no `$ref`.

- `PlumberInvoiceExtraction.cause_category` adds `sewer_backup` and `wear_and_tear`.
- `DeclarationsExtraction` adds `water_backup_sublimit: float | None`.
- `MitigationInvoiceExtraction`: `invoice_number`, `vendor_name`, `start_date`, `end_date`, `cause_description`, `total_amount`.
- `RepairEstimateExtraction`: `estimate_date`, `line_items: list[LineItem]` (description, quantity, unit_price, amount), `subtotal`, `tax`, `total_amount`.
- `AdjusterNotesExtraction`: `inspection_date`, `observed_cause_category`, `standing_water_observed: bool | None`, `affected_rooms`.
- `PhotoObservation`: `room`, `damage_type`, `standing_water: bool | None`.

### 3.2 Critical fields

The Phase 1 set has 12 fields. 2a adds:
- `mitigation_invoice.start_date` and `mitigation_invoice.total_amount`;
- `repair_estimate.subtotal`, `repair_estimate.tax` and `repair_estimate.total_amount`;
- `declarations.water_backup_sublimit`;
- `photo.standing_water`.

Photos are keyed `photo_<n>.<field>`. Their accuracy is reported, but they aren't critical for the gates in 2a.

**Gate-critical keys** are the critical keys without photos and without `declarations.water_backup_sublimit`. Most policies have no back-up endorsement, so a null sublimit is the correct value, and treating it as a weak field would block every straight-through claim. 2b revisits null handling in general.

### 3.3 Prompts and extractor

- `PROMPT_VERSION` moves to `extract-v2`, and each new document type gets its own prompt.
- The extractor takes the MIME type from the document (`application/pdf` or `image/jpeg`) instead of hard-coding PDF.
- Agreement voting (N=3) applies to every document type, photos included.

### 3.4 Rule checks

These are added to `claims_core.trust.checks`. As before, a missing or unparseable input **flags** the check.

| Check id | Flags when |
|---|---|
| `rule.loss_within_policy_term` | (Phase 1) the loss date is outside the term |
| `rule.policy_number_consistent` | (Phase 1) the FNOL and declarations policy numbers differ |
| `rule.dates_in_order` | loss > reported, or loss > plumber service, mitigation start or inspection date |
| `rule.estimate_arithmetic` | Σ line amounts ≠ subtotal, or subtotal + tax ≠ total (tolerance ±$1) |
| `rule.estimate_supported` | estimate total > 2.0 × (mitigation total + plumber total). The ratio is a placeholder, tuned in 2b |
| `rule.photos_match_fnol` | a photo's `room` isn't among the FNOL's `affected_rooms` |

### 3.5 Policy clauses

In `reference/ho3_water_clauses.json`, which stays synthetic and paraphrased:
- **Add** `END-WATER-BACKUP`: the endorsement, which covers water that backs up through sewers or drains or overflows from a sump, up to the sublimit shown in the Declarations.
- **Add** `COND-POLICY-PERIOD`: the policy applies only to loss that occurs during the policy period.
- **Widen** `SEC1-EXCL-WATER` to include water that backs up through sewers or drains, or overflows from a sump.

### 3.6 Agent

The prompt moves to `agent-v2`, covering all 8 scenarios:
- Backup with the endorsement is COVERED within the sublimit and PARTIAL above it, citing `END-WATER-BACKUP`.
- Backup without the endorsement is NOT_COVERED, citing `SEC1-EXCL-WATER`.
- Wear and tear is NOT_COVERED, citing `SEC1-EXCL-WEAR`.
- A loss outside the term is NOT_COVERED, citing `COND-POLICY-PERIOD`.
- A flagged `rule.estimate_supported` routes to SIU.
- **FAST_TRACK only when the claimed amount is ≤ $10,000.** This fixes Phase 1 finding #1.

**The gates make one change:** `amount_under_threshold` uses the **claimed amount**, which is mitigation total + plumber total + repair-estimate total. Phase 1 used the plumber total alone. If any component is missing, the gate fails closed.

For an inflated claim, the claimed amount includes the inflated estimate, so the amount gate alone may already block it. `rule.estimate_supported` is the signal that marks it as SIU rather than just DESK.

The gateway's API and the UI need no structural change: new fields and checks show up in `ClaimView`, and the review page renders them generically.

## 4. Extraction eval

### 4.1 Runner

```
eval-extraction --data-dir data/synth/v2 --split dev|test --mode record|replay
```

- **Where it runs:** in-process, with no Compose and no database. For each claim and document, it calls `extract_document` 3 times through `CassetteLLMClient`, then `aggregate_document_runs`. That's the same code the trust worker uses.
- **Cassettes:** committed under `evals/cassettes/<model>/<prompt_version>/`.
- **Modes:** `record` needs `GOOGLE_API_KEY` and records only the calls that are missing: an existing recording is reused, never overwritten. `replay` is free and fails on any missing recording.
- **Concurrency:** document runs execute in a thread pool (`--workers`). The trust worker does the same (`EXTRACTION_CONCURRENCY`), so a 9-document claim doesn't take 27 sequential calls.

### 4.2 Outputs

- `evals/results/<split>/<model>/<prompt_version>/fields.jsonl` has one row per (claim, document, field). Each row holds the gold value, the predicted majority, the agreement, whether it's correct, the scenario, the document type and the document's `mess` list. This file is the input to 2b's calibration.
- `evals/reports/phase2a-extraction-<split>.md` and `.json` contain:
  - **Headline:** critical-field accuracy on **clean vs messy** packets, against the 95% and 90% targets.
  - **Slices:** accuracy by field, document type, mess transform and scenario.
  - **Checks:** a confusion table per rule check against the expected flags derived from the truth. For example, `estimate_supported` should fire on `inflated_estimate`, `loss_within_policy_term` on `lapsed_policy`, and `estimate_arithmetic` on none.
  - **Cost:** extraction cost and latency per claim, from the recorded token counts.
- No dates appear in report content.

## 5. Running the slice

- `make synth` builds `data/synth/v2` (100 claims) from the committed narratives and photos.
- `make up` seeds **20 dev claims** by default (`SEED_LIMIT`; `claims-ingest --limit`). A demo run costs about $1.50.
- `synth-narratives` and `synth-photos` are one-off commands that need an API key. They're documented in the README, and `make up` never runs them.

## 6. Testing

CI stays key-free. Replaying the eval in CI waits for Phase 7's eval gate.

- **Generator:**
  - the gold rules for each scenario;
  - stratified splits;
  - determinism of each transform, and that the `mess` list is recorded;
  - `missing_field` sets the gold value to `null`;
  - byte-identical regeneration for a few packets.
- **Fact guard:** it accepts faithful text and rejects text that drops or contradicts a required fact (using `FakeLLMClient`).
- **Trust layer:**
  - the new schemas have no `$ref`;
  - each new rule check has pass, flag and missing-input cases;
  - the extractor passes the MIME type through;
  - migration `0003` and the `Policy` sublimit round-trip.
- **Eval:**
  - the scorer handles per-document gold and `null` gold;
  - the slices and the check-confusion table are right;
  - a replay run over a tiny committed fixture dataset with its cassettes works end to end.
- **Agent:** the boundary test still holds, and the `agent-v2` instruction names every scenario rule and the $10,000 limit.

## 7. Budget

| Item | Estimate |
|---|---|
| Photo library (48 images) | about $2 |
| Narratives with fact guard | under $1 |
| Dev extraction record, per prompt iteration (expect 2–3) | $3–4 |
| Test extraction, once | $3–4 |
| `make up` demo | about $1.50 per run |
| **Total** | **about $15–25** |

## 8. Decisions (ADRs)

| ADR | Decision | Alternatives | Why |
|---|---|---|---|
| 0004 | Reproducible synthetic dataset: deterministic rendering and transforms, and only the non-deterministic inputs (narratives, photos) committed | Commit the whole dataset; regenerate everything each time | Byte-identical rebuilds keep cassette keys valid without committing tens of MB of PDFs. |
| 0005 | In-process extraction eval with committed cassettes | Score from the running stack (Phase 1); both | Reruns are free and need no stack. It tests the same code the worker runs. It is the basis of the Phase 7 CI gate. |

## 9. Done when

1. `make synth` regenerates the 100-claim dataset byte for byte, and all 8 scenarios carry the gold labels in §2.2.
2. In the dev report, `rule.loss_within_policy_term` fires on `lapsed_policy` and `rule.estimate_supported` fires on `inflated_estimate`.
   - The other four checks have no positive scenario in 2a, because conflicting values are out of scope.
   - For those four, the report shows them firing exactly where the gold values have a missing input, plus any extraction-caused false positives.
3. The **test** report shows clean and messy critical-field accuracy against the 95% and 90% targets. It is recorded in the README whatever the number is, and a miss becomes a 2b finding.
4. `make up` takes 20 v2 claims end to end with the `agent-v2` prompt. None is left in `CHECKED`.
5. `make lint && make test && make ui-test` pass, and CI is green.

## 10. Carried into 2b

- A second model adapter (Claude) and the LLM sense check.
- Calibration (ECE) from `fields.jsonl`, and data-justified thresholds: agreement, amount, and the `estimate_supported` ratio.
- 5-run consistency, and the agent route and coverage eval against the gold labels.
- Phase 1 findings: the agent's per-call timeout and retry, and the gate's handling of a legitimately `null` critical field.
- Conflicting values across documents: reconsider.
