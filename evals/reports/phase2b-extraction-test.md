# Phase 2b extraction eval (test split)

- Models `gemini-3.6-flash`, `claude-haiku-5-5`, `gpt-6-luna` (one run each, majority vote), prompt `extract-v2`, 50 claims
- Extraction cost per claim: $0.0275; summed call latency per claim: 77601 ms

## Critical-field accuracy

| Packets | Fields | Accuracy | Target |
|---|---|---|---|
| Clean packets | 534 | 99.6% | 95% |
| Messy packets | 459 | 100.0% | 90% |
| All | 993 | 99.8% | |

## By field

| Slice | Fields | Accuracy |
|---|---|---|
| declarations.coverage_a_limit | 50 | 100.0% |
| declarations.deductible | 50 | 100.0% |
| declarations.policy_number | 50 | 100.0% |
| declarations.term_end | 50 | 100.0% |
| declarations.term_start | 50 | 100.0% |
| declarations.water_backup_sublimit | 50 | 100.0% |
| fnol.date_of_loss | 50 | 100.0% |
| fnol.policy_number | 50 | 100.0% |
| fnol.reported_date | 50 | 100.0% |
| mitigation_invoice.start_date | 50 | 100.0% |
| mitigation_invoice.total_amount | 50 | 100.0% |
| photo.standing_water | 93 | 97.9% |
| plumber_invoice.cause_category | 50 | 100.0% |
| plumber_invoice.leak_duration_days | 50 | 100.0% |
| plumber_invoice.service_date | 50 | 100.0% |
| plumber_invoice.total_amount | 50 | 100.0% |
| repair_estimate.subtotal | 50 | 100.0% |
| repair_estimate.tax | 50 | 100.0% |
| repair_estimate.total_amount | 50 | 100.0% |

## By document type

| Slice | Fields | Accuracy |
|---|---|---|
| declarations | 300 | 100.0% |
| fnol | 150 | 100.0% |
| mitigation_invoice | 100 | 100.0% |
| photo | 93 | 97.9% |
| plumber_invoice | 200 | 100.0% |
| repair_estimate | 150 | 100.0% |

## By mess transform

| Slice | Fields | Accuracy |
|---|---|---|
| format_variation | 249 | 100.0% |
| missing_field | 95 | 100.0% |
| none | 667 | 99.7% |
| scan | 98 | 100.0% |

## By scenario

| Slice | Fields | Accuracy |
|---|---|---|
| burst_pipe | 300 | 100.0% |
| external_flood | 97 | 100.0% |
| inflated_estimate | 138 | 100.0% |
| lapsed_policy | 99 | 99.0% |
| long_term_seepage | 123 | 100.0% |
| water_backup_endorsed | 99 | 100.0% |
| water_backup_unendorsed | 39 | 100.0% |
| wear_and_tear | 98 | 99.0% |

## Rule checks vs expected flags

Expected flags come from running the same checks on the gold values.

| Check | TP | FP | FN | TN |
|---|---|---|---|---|
| rule.dates_in_order | 11 | 0 | 0 | 39 |
| rule.estimate_arithmetic | 4 | 0 | 0 | 46 |
| rule.estimate_supported | 7 | 0 | 0 | 43 |
| rule.loss_within_policy_term | 7 | 0 | 0 | 43 |
| rule.photos_match_fnol | 0 | 0 | 0 | 50 |
| rule.policy_number_consistent | 0 | 0 | 0 | 50 |

## Share of claims flagged, by scenario

| Check | burst_pipe | external_flood | inflated_estimate | lapsed_policy | long_term_seepage | water_backup_endorsed | water_backup_unendorsed | wear_and_tear |
|---|---|---|---|---|---|---|---|---|
| rule.dates_in_order | 20.0% | 0.0% | 28.6% | 20.0% | 50.0% | 20.0% | 0.0% | 20.0% |
| rule.estimate_arithmetic | 0.0% | 0.0% | 28.6% | 0.0% | 16.7% | 0.0% | 0.0% | 20.0% |
| rule.estimate_supported | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| rule.loss_within_policy_term | 6.7% | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 20.0% |
| rule.photos_match_fnol | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| rule.policy_number_consistent | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
