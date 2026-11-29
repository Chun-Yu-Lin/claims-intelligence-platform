# Claims Intelligence Platform

Claims intake and triage for US HO-3 **water-damage** claims during a freeze surge. Documents go
in, a trust layer extracts and scores facts, an agent proposes a route and a coverage position
with cited clauses, and a person approves or overrides.

- Executive walkthrough: <https://chun-yu-lin.github.io/claims-intelligence-platform/>
- Architecture (C4 views): [`docs/architecture.md`](docs/architecture.md)
- Design spec: [`docs/specs/claims-platform-domain-architecture-design.md`](docs/specs/claims-platform-domain-architecture-design.md)
- Architecture decisions: [`docs/adr/`](docs/adr/)

## At a glance

Held-out test split (50 synthetic claims). Every figure regenerates from recorded model calls
with `make eval-reports`, and CI fails if one changes or misses its target.

| Metric | Result | Evidence |
|---|---|---|
| Extraction accuracy, clean / messy packets | 99.6% / 100% | [extraction](evals/reports/phase2b-extraction-test.md) |
| Calibration error (ECE) | 0.004 | [calibration](evals/reports/phase2b-calibration-test.md) |
| Retrieval recall@5 | 100% | [retrieval](evals/reports/phase3-retrieval.md) |
| Citation accuracy | 98% | [agent](evals/reports/phase3-agent-test.md) |
| Auto-route share / wrong auto-routes | 26% / 0% | [agent](evals/reports/phase3-agent-test.md) |
| Model cost per claim | $0.067 ($0.028 extraction + $0.039 agent) | [extraction](evals/reports/phase2b-extraction-test.md), [agent](evals/reports/phase3-agent-test.md) |
| Net annual saving, *assumption-based* | $1.63M at 50,000 claims a year | [business case](evals/reports/phase5-business-case.md), [assumptions](evals/business_case.yaml) |

## Run it (one command)

Prerequisites: Docker and three API keys, one per extraction voter: Gemini
([Google AI Studio](https://aistudio.google.com/apikey)), Anthropic and OpenAI.

```bash
cp .env.example .env    # then set GOOGLE_API_KEY, ANTHROPIC_API_KEY and OPENAI_API_KEY
make up                 # Postgres, seed 20 dev claims (SEED_LIMIT), gateway, trust worker, agent, UI
```

- Review UI: <http://localhost:5173>
- Gateway API docs: <http://localhost:8000/docs> · MCP endpoint: `http://localhost:8000/agent/mcp`
- Evals (free, replay recorded model calls on the committed dataset): `make eval-reports` → `evals/reports/`

### On Kubernetes (local)

The same images run on a local [kind](https://kind.sigs.k8s.io) cluster from the Kustomize
`local` overlay (ADR 0008):

```bash
make k8s-up      # kind cluster, images, Secret from .env, Postgres, seed job, all services
make k8s-smoke   # waits until the 20 seeded claims settle, then prints their statuses
make k8s-down    # deletes the cluster
```

The review UI is on <http://localhost:8080>. The `gcp` overlay and the Terraform in
`infra/terraform` describe the same system on GKE Autopilot with Cloud SQL, Cloud Storage and
Vertex AI Gemini; see [`infra/terraform/README.md`](infra/terraform/README.md) to deploy it.

## Development

Prerequisites: uv ≥ 0.12, Docker, Node 24, and pango with HarfBuzz-subset (macOS: `brew install pango`;
Debian/Ubuntu: `libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0`).

```bash
make sync && make test && make ui-test
make eval-gate   # what CI runs: reports regenerate unchanged and meet the domain-spec targets
```

CI also validates the Terraform and both Kustomize overlays (kubeconform) and builds both images.

### Synthetic data and evals

```bash
make synth              # rebuild data/synth/v2 (100 claims) from committed narratives and photos
make eval-reports       # regenerate every eval report from recorded calls and runs (no API key)
make eval-dev           # score extraction on the dev split from recorded calls (no API key)
make eval-dev-record    # record any missing extraction calls (needs all three API keys)
make eval-agent-dev-record   # one live agent pass over dev (needs GOOGLE_API_KEY and Docker)
make eval-thresholds    # re-run the dev-only threshold sweep from recorded results
make eval-retrieval     # retrieval recall@5 over labelled policy queries (no API key)
uv run eval-routing     # voter-set experiment from the stored extraction votes (no API key)
uv run eval-business-case   # cost model from the reports and evals/business_case.yaml
uv run build-policy-index   # re-embed the policy corpus after a clause changes (needs GOOGLE_API_KEY)
```

Extraction votes once per document with each of `gemini-3.6-flash`, `claude-haiku-5-5` and
`gpt-6-luna`; agreement is the share of the three that agree (ADR 0006).

One-off generators, which need an API key and whose output is committed:
`uv run synth-photos` (photo library) and `uv run synth-narratives` (fact-guarded narratives).

## Results

Measured once on the held-out test split (50 synthetic claims) after every threshold was chosen
on dev. Reports: [extraction](evals/reports/phase2b-extraction-test.md),
[calibration](evals/reports/phase2b-calibration-test.md), [agent](evals/reports/phase2b-agent-test.md),
[threshold sweep (dev)](evals/reports/phase2b-thresholds-dev.md).

| Measure | Target | Measured |
|---|---|---|
| Extraction accuracy (critical fields, clean) | ≥95% | 99.6% |
| Extraction accuracy (critical fields, messy) | ≥90% | 100.0% |
| Calibration (ECE) | ≤0.05 | 0.0037; all 976 fields with 3/3 agreement are correct |
| Errors caught by the agreement gate | | 2 of 2, at the cost of flagging 15 of 991 correct fields (1.5%) |
| Auto-route share | ≥50% | 26.0% (dataset ceiling 34.0%; see below) |
| Wrong auto-routes | ≤2% | 0.0% |
| Route and coverage accuracy (accepted set) | | 100.0% over 250 reviews |
| Consistency (5 runs) | ≥95% identical, ≥90% agree with gold | 100.0% identical, 100.0% agree |
| Cost per claim | ≤$1.50 | about $0.05: $0.028 extraction + $0.018 agent |

- **Cross-model voting removed the confident errors.** In Phase 2a, three Gemini runs agreed 3/3
  on 15 of 22 errors (mostly wet-looking photos labelled "water stain"), so the gate could not see
  them. With one vote each from three model families, every 3/3 field on test is correct; Gemini
  alone has 10 errors on the same fields.
- **Auto-route share is capped by the dataset, not the gate.** Only 17 of the 50 test claims have a
  FAST_TRACK gold route. 13 went straight through on every run. The other 4 had a gate-critical
  fact removed by the mess transforms, and the agent sent them to DESK, which the accepted-set gold
  counts as correct.
- **Thresholds from dev.** The agreement gate stays at 3/3 (2/3 added no auto-routes on dev). The
  estimate-support ratio moved from a 2.0 placeholder to 2.3, the midpoint between legitimate
  estimates (up to 1.47x) and inflated ones (from 3.28x). The 10,000 USD limit is a business rule,
  not tuned: the generator uses it to define the FAST_TRACK gold label.
- Every rule check matches its expected flags on test (0 false positives, 0 false negatives).

### Policy retrieval (Phase 3)

The agent (`agent-v4`) no longer has coverage rules or clause IDs in its prompt. It searches a
40-clause HO-3 policy through the `search_policy` MCP tool and cites only what search returned
(ADR 0007). Held-out test split, one run, next to the Phase 2b agent (`agent-v3`), which saw the
rules in its prompt:

| Measure | Target | agent-v4 (search) | agent-v3 (rules in prompt) |
|---|---|---|---|
| Retrieval recall@5 (20 labelled queries) | ≥90% | 100.0% | |
| Citation accuracy (all gold clauses cited) | ≥90% | 98.0% | |
| Route accuracy (accepted set) | | 100.0% | 100.0% |
| Coverage accuracy (accepted set) | | 98.0% | 100.0% |
| Wrong auto-routes | ≤2% | 0.0% | 0.0% |
| Auto-route share | | 26.0% | 26.0% |
| Agent cost per review | | $0.039 | $0.018 |

Reports: [retrieval](evals/reports/phase3-retrieval.md), [agent (test)](evals/reports/phase3-agent-test.md).
The one test miss is a wear-and-tear claim answered PARTIAL: the agent read the water damage from
a corroded fitting as covered accidental discharge and only the fitting as excluded. Real HO-3
forms do cover such ensuing water damage; this dataset's gold labels simplify it to NOT_COVERED.

### Voter sets and business case (Phase 5)

Every subset of the three extraction voters, re-voted from the stored votes
([dev](evals/reports/phase5-voter-sets-dev.md), [test](evals/reports/phase5-voter-sets-test.md)).
The pair `claude-haiku-5-5` + `gpt-6-luna` lets no wrong field through at full agreement on
either split, the same as all three, at $0.0042 instead of $0.0275 per claim. ADR 0010
recommends it as the next default; the measured setup above still uses all three.

The [business case](evals/reports/phase5-business-case.md) combines the measured costs and
auto-route share with stated assumptions in [`evals/business_case.yaml`](evals/business_case.yaml)
(claim volume, adjuster minutes and cost, platform and build cost). At the defaults it shows a net
saving of $1.63M a year and a payback of about one month. Almost all of it comes from the assumed
drop from 45 to 15 adjuster minutes per reviewed claim, which no pilot has measured yet.

## Known limitations

- The business case rests on assumptions, above all the adjuster minutes per claim with and
  without the assembled evidence; none has been validated with an insurer.

- Static dev bearer tokens for the gateway and no user sign-in. On GCP the workloads use Workload
  Identity, but the gcp overlay and Terraform have been validated, not applied: there is no project
  yet, and there is one overlay rather than staging and prod.
- Claude and OpenAI are called with API keys on every runtime; only Gemini moves to Vertex AI.
- The policy corpus is small (40 clauses) and hand-written; search is vector-only, and there is no
  groundedness check of the rationale against the cited wording.
- The gold labels treat wear-and-tear water damage as fully excluded, unlike real HO-3 ensuing-loss
  wording, so a correct PARTIAL reading counts as a miss.
- No OpenTelemetry tracing yet; logs are structured JSON per service.
- The synthetic mix is stratified by scenario, not sampled like a freeze surge, so the auto-route
  share cannot reach the 50% target on this dataset (ceiling 34% on test).
- The thresholds were chosen on 50 dev claims where every legitimate estimate and every inflated
  one sit far apart; real claims will overlap, and the ratio should be re-fitted on real data.
- The PDF templates name fonts they do not embed, so rendering depends on each platform's fallback
  font. The dataset is therefore committed (ADR 0009): CI replays those exact bytes, and running
  `make synth` on Linux produces PDFs the macOS-recorded cassettes do not match.
