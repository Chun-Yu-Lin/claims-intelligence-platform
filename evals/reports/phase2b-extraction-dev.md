# Phase 2b extraction eval (dev split)

- Models `gemini-3.6-flash`, `claude-haiku-5-5`, `gpt-6-luna` (one run each, majority vote), prompt `extract-v2`, 50 claims
- Extraction cost per claim: $0.0276; summed call latency per claim: 75623 ms

## Critical-field accuracy

| Packets | Fields | Accuracy | Target |
|---|---|---|---|
| Clean packets | 635 | 100.0% | 95% |
| Messy packets | 359 | 99.7% | 90% |
| All | 994 | 99.9% | |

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
| photo.standing_water | 94 | 98.9% |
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
| photo | 94 | 98.9% |
| plumber_invoice | 200 | 100.0% |
| repair_estimate | 150 | 100.0% |

## By mess transform

| Slice | Fields | Accuracy |
|---|---|---|
| format_variation | 174 | 100.0% |
| missing_field | 61 | 100.0% |
| none | 758 | 99.9% |
| scan | 85 | 100.0% |

## By scenario

| Slice | Fields | Accuracy |
|---|---|---|
| burst_pipe | 297 | 99.7% |
| external_flood | 97 | 100.0% |
| inflated_estimate | 138 | 100.0% |
| lapsed_policy | 99 | 100.0% |
| long_term_seepage | 120 | 100.0% |
| water_backup_endorsed | 100 | 100.0% |
| water_backup_unendorsed | 41 | 100.0% |
| wear_and_tear | 102 | 100.0% |

## Rule checks vs expected flags

Expected flags come from running the same checks on the gold values.

| Check | TP | FP | FN | TN |
|---|---|---|---|---|
| rule.dates_in_order | 6 | 0 | 0 | 44 |
| rule.estimate_arithmetic | 1 | 0 | 0 | 49 |
| rule.estimate_supported | 7 | 0 | 0 | 43 |
| rule.loss_within_policy_term | 5 | 0 | 0 | 45 |
| rule.photos_match_fnol | 0 | 0 | 0 | 50 |
| rule.policy_number_consistent | 0 | 0 | 0 | 50 |

## Share of claims flagged, by scenario

| Check | burst_pipe | external_flood | inflated_estimate | lapsed_policy | long_term_seepage | water_backup_endorsed | water_backup_unendorsed | wear_and_tear |
|---|---|---|---|---|---|---|---|---|
| rule.dates_in_order | 6.7% | 0.0% | 14.3% | 40.0% | 33.3% | 0.0% | 0.0% | 0.0% |
| rule.estimate_arithmetic | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 20.0% | 0.0% | 0.0% |
| rule.estimate_supported | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| rule.loss_within_policy_term | 0.0% | 0.0% | 0.0% | 100.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| rule.photos_match_fnol | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
| rule.policy_number_consistent | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% |
