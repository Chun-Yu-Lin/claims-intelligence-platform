# Phase 3 agent eval (test split)

- 50 claims × 1 run(s); prompt `agent-v4`; gate min_agreement 1, max_amount 10,000 USD
- Agent cost per claim review: $0.0391
- Accepted set: the gold route and coverage, plus DESK / NEEDS_INFO when the mess removed a gate-critical fact

| Metric | Value | Target |
|---|---|---|
| Route accuracy (accepted set) | 100.0% | |
| Coverage accuracy (accepted set) | 98.0% | |
| Citation accuracy (all gold clauses cited) | 98.0% | ≥90% |
| Extra citations (outside the gold set) | 16.0% | |
| Auto-route share | 26.0% | ≥50% |
| Dataset ceiling (gold FAST_TRACK share) | 34.0% | |
| Auto-route recall (of gold FAST_TRACK) | 76.5% | |
| Wrong auto-routes | 0.0% | ≤2% |
| Escalations (no recommendation) | 0 | |

## By scenario

| Scenario | Reviews | Accepted | Straight-through |
|---|---|---|---|
| burst_pipe | 15 | 100.0% | 66.7% |
| external_flood | 5 | 100.0% | 0.0% |
| inflated_estimate | 7 | 100.0% | 0.0% |
| lapsed_policy | 5 | 100.0% | 0.0% |
| long_term_seepage | 6 | 100.0% | 0.0% |
| water_backup_endorsed | 5 | 100.0% | 60.0% |
| water_backup_unendorsed | 2 | 100.0% | 0.0% |
| wear_and_tear | 5 | 80.0% | 0.0% |
