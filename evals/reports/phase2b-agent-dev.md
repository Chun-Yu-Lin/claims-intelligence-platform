# Phase 2b agent eval (dev split)

- 50 claims × 1 run(s); prompt `agent-v3`; gate min_agreement 1, max_amount 10,000 USD
- Agent cost per claim review: $0.0176
- Accepted set: the gold route and coverage, plus DESK / NEEDS_INFO when the mess removed a gate-critical fact

| Metric | Value | Target |
|---|---|---|
| Route accuracy (accepted set) | 100.0% | |
| Coverage accuracy (accepted set) | 100.0% | |
| Auto-route share | 30.0% | ≥50% |
| Dataset ceiling (gold FAST_TRACK share) | 38.0% | |
| Auto-route recall (of gold FAST_TRACK) | 78.9% | |
| Wrong auto-routes | 0.0% | ≤2% |
| Escalations (no recommendation) | 0 | |

## By scenario

| Scenario | Reviews | Accepted | Straight-through |
|---|---|---|---|
| burst_pipe | 15 | 100.0% | 80.0% |
| external_flood | 5 | 100.0% | 0.0% |
| inflated_estimate | 7 | 100.0% | 0.0% |
| lapsed_policy | 5 | 100.0% | 0.0% |
| long_term_seepage | 6 | 100.0% | 0.0% |
| water_backup_endorsed | 5 | 100.0% | 60.0% |
| water_backup_unendorsed | 2 | 100.0% | 0.0% |
| wear_and_tear | 5 | 100.0% | 0.0% |
