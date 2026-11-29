# Phase 5 business case

Every input is either measured (from a committed eval report) or a stated assumption (from `evals/business_case.yaml`). Everything else is derived from them.

## Measured inputs

| Input | Value | Source |
|---|---|---|
| extraction_cost_per_claim_usd | 0.0275 | `phase2b-extraction-test.cost_per_claim_usd` |
| agent_cost_per_claim_usd | 0.0391 | `phase3-agent-test.agent_cost_per_claim_usd` |
| auto_route_share | 0.26 | `phase3-agent-test.auto_route_share` |
| auto_route_ceiling | 0.34 | `phase3-agent-test.auto_route_ceiling` |
| wrong_auto_routes | 0 | `phase3-agent-test.wrong_auto_routes` |

## Assumptions

| Assumption | Value | Note |
|---|---|---|
| claims_per_year | 50,000 | Water-damage claims handled in a year, freeze surge included. |
| manual_minutes_per_claim | 45 | Intake and triage done fully by hand, from reading the documents to choosing a route. |
| assisted_minutes_per_claim | 15 | An adjuster reviewing a claim sent to a person, with extracted facts and cited clauses. |
| auto_route_minutes_per_claim | 3 | A spot check of a claim the system closes straight through. |
| adjuster_cost_per_hour_usd | 60 | Loaded adjuster cost per hour. |
| platform_cost_per_month_usd | 1,500 | GKE Autopilot, Cloud SQL and storage, estimated from list prices. |
| build_cost_usd | 150,000 | One-off implementation and rollout. |

## Annual result (measured auto-route share)

| Line | Value |
|---|---|
| Manual process | $2,250,000 |
| Automated: model calls | $3,330 |
| Automated: platform | $18,000 |
| Automated: reviewer time | $594,000 |
| Automated: total | $615,330 |
| **Net saving** | **$1,634,670** |
| Adjuster hours saved | 27,600 |
| Reviewer minutes per claim | 11.9 |
| Cost per claim, manual | $45.00 |
| Cost per claim, automated | $12.31 |
| Payback on the build cost | 1.1 months |

## Sensitivity

| Auto-route share | Assisted minutes | Net saving | Payback |
|---|---|---|---|
| measured (26%) | 10 | $1,819,670 | 1.0 months |
| measured (26%) | 15 | $1,634,670 | 1.1 months |
| measured (26%) | 20 | $1,449,670 | 1.2 months |
| dataset ceiling (34%) | 10 | $1,847,670 | 1.0 months |
| dataset ceiling (34%) | 15 | $1,682,670 | 1.1 months |
| dataset ceiling (34%) | 20 | $1,517,670 | 1.2 months |
| target (50%) | 10 | $1,903,670 | 0.9 months |
| target (50%) | 15 | $1,778,670 | 1.0 months |
| target (50%) | 20 | $1,653,670 | 1.1 months |

Not included: claim payouts and leakage, integration with core claims systems, change management, and the cost of the quality-assurance sample beyond the spot-check minutes.
