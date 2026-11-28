# Phase 2b threshold sweep (dev split)

Gates recomputed offline from the recorded dev extraction, rule checks and agent run.
Selection rule: the highest auto-route share with wrong auto-routes ≤ 2%; a tie goes to the stricter threshold.

## Agreement gate

| min_agreement | Auto-route share | Straight-through | Wrong auto-routes |
|---|---|---|---|
| 1 | 30.0% | 15 | 0 (0.0%) |
| 0.6667 | 30.0% | 15 | 0 (0.0%) |

**Chosen:** 1

## Estimate-support ratio

Repair estimate total ÷ (mitigation total + plumber total), from extracted values.

- Highest ratio among other scenarios: 1.47
- Lowest ratio among inflated estimates: 3.28
- Claims without all three amounts: 0
- **Chosen:** 2.3 (midpoint of the gap, rounded down)

## Amount limit

Not swept. Gold FAST_TRACK is defined by the 10,000 USD limit, so it stays a business rule.
