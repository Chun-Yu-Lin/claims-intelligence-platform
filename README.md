# Claims Intelligence Platform

Claims intake and triage for US HO-3 **water-damage** claims during a freeze surge. Documents go
in, a trust layer extracts and scores facts, an agent proposes a route and a coverage position
with cited clauses, and a person approves or overrides.

- Design spec: [`docs/specs/claims-platform-domain-architecture-design.md`](docs/specs/claims-platform-domain-architecture-design.md)
- Architecture decisions: [`docs/adr/`](docs/adr/)

## Quickstart (development)

Prerequisites: [uv](https://docs.astral.sh/uv/) ≥ 0.12, Docker.

```bash
make sync        # install all workspace packages + dev tools
cp .env.example .env
make db-up       # start Postgres
make migrate     # apply SQL migrations
make test        # unit + integration tests (integration tests start their own Postgres)
```

## Results

| Measure | Target | Measured |
|---|---|---|
| Extraction accuracy (critical fields, clean) | ≥95% | not yet measured |
| Calibration (ECE) | ≤0.05 | not yet measured |
| Auto-route share | ≥50% | not yet measured |
| Wrong auto-routes | ≤2% | not yet measured |
| Cost per claim | ≤$1.50 | not yet measured |
| Consistency (5 runs) | ≥95% | not yet measured |
