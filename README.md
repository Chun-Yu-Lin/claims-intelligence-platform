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

Prerequisites: uv ≥ 0.12, Docker, Node 24, and pango with HarfBuzz-subset (macOS: `brew install pango`;
Debian/Ubuntu: `libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0`).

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

| Measure | Target | Measured (Phase 2a, 50 held-out synthetic claims) |
|---|---|---|
| Extraction accuracy (critical fields, clean) | ≥95% | 99.4% on the held-out test split ([report](evals/reports/phase2a-extraction-test.md)) |
| Extraction accuracy (critical fields, messy) | ≥90% | 98.5% on the held-out test split |
| Calibration (ECE) | ≤0.05 | Phase 2b |
| Auto-route share | ≥50% | Phase 2b |
| Wrong auto-routes | ≤2% | Phase 2b |
| Cost per claim | ≤$1.50 | $0.07 extraction only (3 runs x 6 docs + photos); agent tokens in Phase 2b |
| Consistency (5 runs) | ≥95% | Phase 2b |

Every rule check matches its expected flags on the test split (0 false positives, 0 false negatives).
All 10 test errors are one pattern: three generated photos labelled "water stain, no standing water"
show a wet, glossy floor, and the model reads them as standing water, mostly with 3/3 agreement.
That is label noise in the photo library, kept on purpose as a confidently-wrong case for Phase 2b's
calibration work.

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
