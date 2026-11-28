# Phase 2b agent eval (test split)

- 50 claims × 5 run(s); prompt `agent-v3`; gate min_agreement 1, max_amount 10,000 USD
- Agent cost per claim review: $0.0181
- Accepted set: the gold route and coverage, plus DESK / NEEDS_INFO when the mess removed a gate-critical fact

| Metric | Value | Target |
|---|---|---|
| Route accuracy (accepted set) | 100.0% | |
| Coverage accuracy (accepted set) | 100.0% | |
| Auto-route share | 26.0% | ≥50% |
| Dataset ceiling (gold FAST_TRACK share) | 34.0% | |
| Auto-route recall (of gold FAST_TRACK) | 76.5% | |
| Wrong auto-routes | 0.0% | ≤2% |
| Escalations (no recommendation) | 0 | |
| Identical across runs | 100.0% | ≥95% |
| Majority agrees with gold | 100.0% | ≥90% |

## By scenario

| Scenario | Reviews | Accepted | Straight-through |
|---|---|---|---|
| burst_pipe | 75 | 100.0% | 66.7% |
| external_flood | 25 | 100.0% | 0.0% |
| inflated_estimate | 35 | 100.0% | 0.0% |
| lapsed_policy | 25 | 100.0% | 0.0% |
| long_term_seepage | 30 | 100.0% | 0.0% |
| water_backup_endorsed | 25 | 100.0% | 60.0% |
| water_backup_unendorsed | 10 | 100.0% | 0.0% |
| wear_and_tear | 25 | 100.0% | 0.0% |
