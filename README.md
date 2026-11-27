# Claims Intelligence Platform

Claims intake and triage for US HO-3 **water-damage** claims during a freeze surge. Documents go
in, a trust layer extracts and scores facts, an agent proposes a route and a coverage position
with cited clauses, and a person approves or overrides.

- Design spec: [`docs/specs/claims-platform-domain-architecture-design.md`](docs/specs/claims-platform-domain-architecture-design.md)
- Architecture decisions: [`docs/adr/`](docs/adr/)

## Run it (one command)

Prerequisites: Docker, a Gemini API key ([Google AI Studio](https://aistudio.google.com/apikey)).

```bash
cp .env.example .env    # then set GOOGLE_API_KEY
make up                 # Postgres, seed 20 dev claims (SEED_LIMIT), gateway, trust worker, agent, UI
```

- Review UI: <http://localhost:5173>
- Gateway API docs: <http://localhost:8000/docs> · MCP endpoint: `http://localhost:8000/agent/mcp`
- Extraction eval (free, replays recorded model calls): `make synth && make eval-dev` → `evals/reports/phase2a-extraction-dev.md`

## Development

Prerequisites: uv ≥ 0.12, Docker, Node 24, and on macOS `brew install pango`.

```bash
make sync && make test && make ui-test
```

### Synthetic data and evals

```bash
make synth              # rebuild data/synth/v2 (100 claims) from committed narratives and photos
make eval-dev           # score extraction on the dev split from recorded calls (no API key)
make eval-dev-record    # record any missing calls (needs GOOGLE_API_KEY)
```

One-off generators, which need an API key and whose output is committed:
`uv run synth-photos` (photo library) and `uv run synth-narratives` (fact-guarded narratives).

## Results

| Measure | Target | Measured (Phase 1, 20 clean synthetic claims) |
|---|---|---|
| Extraction accuracy (critical fields, clean) | ≥95% | 100.0% ([report](evals/reports/phase1-extraction.md)) |
| Calibration (ECE) | ≤0.05 | Phase 2 |
| Auto-route share | ≥50% | Phase 2 |
| Wrong auto-routes | ≤2% | Phase 2 |
| Cost per claim | ≤$1.50 | Phase 2 (per-run cost already recorded in `extraction_runs`) |
| Consistency (5 runs) | ≥95% | Phase 2 |

## Known limitations

- Static dev bearer tokens; real identity (OIDC / Workload Identity) arrives in Phase 7.
- Coverage rules are in the agent prompt; retrieval over policy wording + a coverage specialist arrive in Phase 3.
- No fraud model: the risk gate is disabled and says so in every recommendation's gate results (Phase 5).
- Gate thresholds (agreement 3/3, $10,000) are placeholders until Phase 2 justifies them with data.
- No OpenTelemetry tracing yet; logs are structured JSON per service.
- The agent's model calls have no per-call timeout or retry: a stalled or dropped Gemini call
  uses up the review budget and the claim fails closed to review (2 of 20 in the first run).
- Gate thresholds and the `rule.estimate_supported` ratio (2.0x) are placeholders until Phase 2b.
- The dataset is byte-reproducible per platform; recorded eval calls from macOS will not replay
  against a dataset built on Linux (see ADR 0004).
