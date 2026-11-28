# Claims Intelligence Platform — Domain & Architecture Design

- **Status:** Draft for review
- **Scope:** Business problem, domain model, system architecture, build order, and cross-cutting concerns shared by all modules. Each module (see `docs/initial_build_ideas.md`) gets its own spec → plan → implementation cycle that builds on this document.

---

## 1. Business problem

### 1.1 Setting

A fictional regional US homeowners carrier (working name **"Lone Star Mutual"**) writes **HO-3** policies. This project covers **water-damage claims** only. Motor and other property perils are out of scope.

- **Normal volume:** about 300 water-damage claims per month.
- **Surge:** a hard freeze bursts pipes across the region (like Texas in February 2021). About **3,000 claims arrive in two weeks**, roughly 10x normal.

### 1.2 Pain

1. **Backlog.** Every claim needs an adjuster to read the FNOL, declarations, invoices, estimate and notes before setting a route and a coverage position. That takes about **45 minutes of adjuster time per claim** (a stated assumption; it is the as-is baseline). During a surge, even simple burst-pipe claims wait weeks.
2. **Inconsistency.** Temporary and independent adjusters apply HO-3 water exclusions unevenly. The main ones are:
   - continuous or repeated seepage over 14 days,
   - wear, tear and deterioration,
   - flood or surface water,
   - water backup without the endorsement,
   - mold limits.

   The result is leakage (overpayment) on one side and wrongful-denial complaints on the other.

### 1.3 What the system does

For each claim, the system:

1. Extracts typed facts from the claim packet and scores each fact's reliability (the trust layer).
2. Has an agent propose:
   - a **triage route**: `FAST_TRACK | DESK | FIELD | SIU`, and
   - a **coverage position**: `COVERED | PARTIAL | NOT_COVERED | NEEDS_INFO`, citing the clause ids that support it.
3. Sends the claim **straight-through** (no human touch) only when **every** gate passes:
   - all critical fields are high-confidence,
   - no check flags,
   - coverage is `COVERED`,
   - the fraud score is below threshold,
   - the claimed amount is below the $ threshold.

   A random **5–10% sample** of straight-through claims is audited afterwards.
4. Sends everything else to a human reviewer with the evidence pre-assembled.

**Denials and partial-coverage positions always go to a human.** This follows from the `COVERED` gate, and it matches US unfair-claims-practice expectations.

**Out of scope:** reserves, settlement amounts, payments, and customer communications.

### 1.4 Success measures and targets

The targets below are fixed before any code is written. They may be revised **once**, with a written justification, after the first measured baseline.

| Measure | Definition (summary) | Target |
|---|---|---|
| Handling time | Human minutes per claim to reach a route and coverage decision | ≤10 min (auto-routed), ≤25 min (escalated); baseline about 45 min |
| Extraction accuracy | Field-level exact or normalised match vs. ground truth, on critical fields | ≥95% on clean docs, ≥90% on messy docs |
| Calibration | Expected calibration error (ECE) of field confidence vs. correctness | ≤0.05 |
| Auto-route share | Share of claims routed straight-through | ≥50% |
| Wrong auto-routes | Share of straight-through claims whose gold label is not covered, SIU, or a different route | ≤2% |
| Cost per claim | Model + compute cost | ≤$1.50 |
| Consistency | Same route and coverage across 5 repeated runs; agreement with gold labels | ≥95% identical; ≥90% agreement |

**README headline:** *"In a freeze surge, ≥50% of water claims are handled straight-through. The rest reach a human with the evidence pre-assembled, and every coverage call cites its clause."*

---

## 2. Synthetic data

### 2.1 Claim packet contents

| Document | Purpose |
|---|---|
| FNOL form | Date of loss, reported cause, affected rooms, occupancy, contact details |
| Declarations page | Policy number, term dates, Coverage A–D limits, deductible, endorsements |
| Mitigation company invoice | Water extraction and drying work: line items, dates, totals, cause description |
| Plumber invoice | Cause evidence (e.g. "burst supply line" vs. "corroded slow leak"), repair date |
| Contractor repair estimate | Xactimate-style line items, subtotals and tax. Stress-tests extraction and carries the inflation fraud signal |
| Adjuster / call-centre notes | Free text. Also the place where prompt-injection test cases are hidden |
| Photos (1–3 per packet) | AI-generated images with simple labels: room, damage type, standing water (y/n). A vision model checks them for consistency with the FNOL |

**Retrieval corpus:** synthetic HO-3-style policy wordings, plus endorsements such as water backup / sump overflow.

### 2.2 Generation approach: truth-first hybrid

1. Sample a structured **true claim** (Pydantic) and attach a **scenario label**. Examples: burst pipe → covered; long-term seepage → excluded; flood → excluded; backup with endorsement → covered up to the sublimit; inflated estimate → SIU; lapsed policy → not covered.
2. Render the forms, invoices and estimates from **HTML templates into PDFs**.
3. Use an LLM to write **only the free text** (notes, cause narratives), conditioned on the true claim.
4. Apply controlled **mess transforms** to a known share of packets: scan noise, rotation, missing fields, conflicting values across documents.

Because the truth is sampled first, ground truth is exact by construction, and the amount of messiness is a measured parameter rather than an accident.

### 2.3 Legacy claims database

A mock legacy database for policies and historical claims, messy by design: duplicates, inconsistent cause codes, missing keys. It is migrated into the governed model in Module 2.

---

## 3. Domain model

### 3.1 Entities

| Group | Entity | Key contents |
|---|---|---|
| Reference | `Policy` | policy number, insured party, property address, term start/end, form (`HO-3`) |
| | `Coverage` | per policy: Coverage A–D limits, deductible |
| | `Endorsement` | e.g. water backup (HO 04 95 style) with its sublimit |
| | `Party` | insured, plumber, mitigation vendor, contractor, adjuster (**PII**) |
| | `PolicyClause` | clause id, section path, text, form version (the retrieval corpus) |
| Intake | `Claim` | claim number, policy, reported date, `cat_event_code` (e.g. `FREEZE-2026-02`), current status |
| | `Document` | type, storage URI, content hash, page count |
| Trust layer | `ExtractionRun` | document, model, prompt version, run index (1..N), tokens, cost, latency |
| | `ExtractedField` | field name, normalised value, agreement score, evidence span (doc, page, bounding box), source run ids |
| | `CheckResult` | check id (rule or LLM), pass/flag, reason, the fields involved |
| Decisioning | `RiskScore` | model version, score, top contributing features |
| | `CoverageOpinion` | from the specialist agent: position, cited clause ids, rationale |
| | `AgentRecommendation` | route, coverage position, cited clauses, rationale, gate results, model and prompt versions |
| | `ReviewDecision` | reviewer, approve/override, final route and coverage, **required reason**, field corrections |
| Audit | `ClaimStatusEvent` | from status → to status, actor (system/agent/human), timestamp, reason |
| | `ToolCallLog` | caller role, tool, arguments hash, result status, latency, trace id |

### 3.2 Claim lifecycle (state machine)

```
RECEIVED → EXTRACTED → CHECKED → AGENT_REVIEWED ─┬→ STRAIGHT_THROUGH ─→ CLOSED_TRIAGE
                                                  │        └─(5–10% sample)→ QA_SAMPLED → CLOSED_TRIAGE
                                                  └→ IN_REVIEW ─→ DECIDED ─→ CLOSED_TRIAGE
any non-terminal state ─→ FAILED (retryable; attempt count incremented) ─→ the state before the failure
IN_REVIEW ─→ NEEDS_INFO ─→ RECEIVED (new documents attached)
```

Only the transitions listed above are allowed. Every transition writes a `ClaimStatusEvent` **in the same transaction** as the status change.

### 3.3 Modelling principles

1. **Extracted facts are separate from accepted facts.** A reviewer's correction creates a new version of the field. The original extraction is never modified. This makes the per-field human correction rate measurable, and that rate feeds calibration monitoring.
2. **Every output is version-stamped.** Recommendations, opinions and decisions record the model, prompt, policy-form and risk-model versions they used. This supports model-upgrade regression testing and historical "why" questions.
3. **Facts and events are append-only.** This applies to runs, checks, recommendations, decisions and status events. In the lakehouse, Iceberg snapshots add time travel on top.

---

## 4. Architecture

### 4.1 Style

A **modular monolith with ports and adapters**: one shared Python core library plus a small number of deployable services.

- **Postgres** is the **operational system of record** (OLTP).
- An **Iceberg lakehouse** queried through BigQuery (locally, DuckDB) is the **system of analysis and governance** (OLAP).

The runtime is **local-first**: the whole system runs with one command (Docker Compose). The real GCP stack is provisioned with Terraform on demand for demos and staging, then torn down. Target spend is about $10–30 per month.

### 4.2 Containers

```
                         ┌──────────────┐
  Reviewer ─────────────▶│  review-ui   │ (TypeScript, React)
                         └──────┬───────┘
                                │ REST (client generated from OpenAPI)
┌──────────────┐  MCP    ┌──────▼───────────┐   SQL    ┌──────────┐
│ agent-service│────────▶│  claims-gateway  │────────▶ │ Postgres │◀── trust-worker
│ (Python ADK) │         │  (Python:        │          └────┬─────┘
└──────┬───────┘         │  FastMCP+FastAPI)│               │ batch export
       │ A2A             │  RBAC, validation│ HTTP     ┌────▼─────────────────┐
┌──────▼───────┐  MCP    │  audit, gates    │────────▶ │ ml-api (Python)      │
│  coverage-   │────────▶│                  │          │ /retrieve /risk-score│
│  specialist  │(read-   └──────────────────┘          └──────────────────────┘
└──────────────┘ only)
 Object store (raw docs)   Iceberg tables + BigQuery/DuckDB   Batch jobs
```

| Container | Language | Responsibility |
|---|---|---|
| `trust-worker` | Python | Claims `RECEIVED` work items, runs extraction N times through the `LLMClient` port, runs rule and LLM checks, writes `ExtractionRun`/`ExtractedField`/`CheckResult`, and moves the claim to `CHECKED`. |
| `agent-service` | Python (ADK) | Claims `CHECKED` work items. Gathers facts, clauses and the risk score **only through MCP tools**, requests a `CoverageOpinion` over A2A, reconciles disagreements, and submits an `AgentRecommendation`. |
| `coverage-specialist` | Python (ADK) | A2A server with its own prompt and a read-only MCP role. Returns a structured `CoverageOpinion`. |
| `claims-gateway` | Python (FastMCP + FastAPI) | The **only** path to live data for agents and the UI. One shared tool layer exposed as MCP (for agents) and REST (for the UI), with role-based access control, Pydantic validation and audit logging on every call. **Enforces the straight-through gates deterministically:** the agent proposes, and gateway code decides `STRAIGHT_THROUGH` vs. `IN_REVIEW`. |
| `review-ui` | TypeScript (React) | Review queue, per-field confidence with evidence highlighting, agent reasoning, approve/override with a required reason. |
| `ml-api` | Python | `/retrieve` (hybrid keyword + vector search over policy clauses) and `/risk-score` (fraud model). |
| Batch jobs | Python | Postgres → Iceberg export, legacy migration, Spark (dedup, reconciliation, fraud features), dbt, index build, model training, eval runner, canary. |

**Work queues:** Postgres tables claimed with `SELECT … FOR UPDATE SKIP LOCKED`. No separate broker. During a surge, queue depth is the scaling signal for the workers.

### 4.3 Ports and adapters

The `RUNTIME=local|gcp` setting selects which adapters are used.

| Port | Local adapter | GCP adapter |
|---|---|---|
| `OperationalDB` | Postgres container | Cloud SQL for Postgres (stopped when idle) |
| `ObjectStore` | Filesystem / MinIO | Cloud Storage |
| `TableCatalog` | PyIceberg SQL catalog + DuckDB | BigLake / BigQuery Iceberg tables |
| `LLMClient` | Gemini and Claude APIs | Vertex AI (Gemini, Claude) |
| `VectorIndex` | DuckDB or LanceDB | BigQuery vector search |
| `RiskScorer` | In-process model | Vertex AI endpoint |

### 4.4 Data flow

1. A packet is uploaded. Raw files go to the `ObjectStore` (raw zone), and a `Claim` row is created as `RECEIVED`.
2. `trust-worker` extracts and checks the claim → `CHECKED`.
3. `agent-service` reviews it through MCP and A2A, then submits a recommendation. The gateway evaluates the gates → `STRAIGHT_THROUGH` or `IN_REVIEW`.
4. A reviewer decides in `review-ui` → `DECIDED`.
5. A batch export lands Postgres tables in Iceberg raw. dbt and Spark build curated marts, which feed analytics, fraud-model training, evals and monitoring. PII is policy-tagged and lineage is recorded.
6. Policy reference data, migrated and curated in the lakehouse, is published back to Postgres (reverse ETL) for low-latency lookup.

---

## 5. Build order

The order follows a **walking skeleton**: one claim flows end to end first, then modules are deepened one at a time. ADRs are written when each decision is made.

| Phase | Outcome | Modules |
|---|---|---|
| 0. Foundations | git, uv workspace, Docker Compose (Postgres), domain models, state machine with tests, CI for lint and tests | — |
| 1. Thin slice | About 20 clean claims across 3 scenarios (burst pipe → covered, seepage → excluded, flood → excluded) using FNOL, declarations and plumber invoice. One model with N=3 agreement, 2 rule checks, gateway tools `get_claim` and `record_recommendation` plus the gates, a minimal ADK agent, a bare review UI, and a first extraction-accuracy number. **One command runs everything locally.** | 1, 5, 6, 7 (thin) |
| 2a. Realistic data | 100-claim dataset over 8 scenarios, all doc types plus photos, mess transforms, LLM narratives with a fact guard, more rule checks, in-process extraction eval with cassettes, accuracy on clean vs messy docs ([spec](phase-2a-messy-data-design.md)) | 1, 7 |
| 2b. Trust measurement | Cross-model voting (Gemini, Claude, OpenAI), calibration (ECE), routing thresholds justified by data, consistency and agent evals | 1, 7 |
| 3. Policy retrieval | 40-clause HO-3 corpus, semantic search as an MCP tool, procedure-only agent prompt, retrieval recall and citation accuracy evals ([spec](phase-3-policy-retrieval-design.md)) | 3, 5 |
| 4. Governed data layer | Iceberg export, legacy migration with a reconciliation report, dbt marts, Spark job with a tuning note, catalog, lineage, PII policy tags, data contracts | 2 |
| 5. Fraud model | Baseline → calibrated model → cost-based threshold, `/risk-score`, drift baseline, explanations in the UI | 4 |
| 6. Agent hardening + UI | OWASP-mapped guardrails (injection via notes, PII, least privilege), session memory, all escalation paths tested, evidence highlighting, end-to-end UI test | 5, 6 |
| 7. Platform + GCP | Images, Terraform, GKE + Kustomize overlays, GitHub Actions with the eval gate, GCP adapters, canary, drift alert that opens an issue | 7, 8 |
| 8. Business case + docs | Model-routing experiment, cost model, value summary, C4 on GitHub Pages, demo scripts, tutorial | 9, 10 |

**Known risk:** Phase 1 introduces five technologies at once (Postgres, ADK, FastMCP, React, LLM extraction). Its implementation plan must be broken into very small steps.

---

## 6. Cross-cutting concerns

### 6.1 Repository layout (uv workspace)

```
packages/claims_core/     domain models, state machine, ports, adapters, trust logic
packages/synthdata/       truth-first generator, templates, mess transforms
services/trust_worker/  services/agent_service/  services/coverage_specialist/
services/claims_gateway/  services/ml_api/  services/review_ui/ (TS)
jobs/                     export, legacy_migration, spark, dbt/, training, canary
evals/                    datasets (held-out), suites, judge validation, reports
infra/                    terraform/, k8s/ (kustomize base + staging/prod overlays)
docs/                     adr/, c4/ (Structurizr), specs/, runbook, workflow redesign
```

The existing `src/agentic_document_intelligence` package becomes `packages/claims_core`.

### 6.2 Error handling: fail closed

Any failure routes the claim to a human. Nothing is ever straight-through by default.

- **LLM call failure:** retry with backoff; after *k* attempts the claim moves to `FAILED` (retryable).
- **Output that doesn't match the schema:** one repair attempt. If that fails, the field is marked missing, which gives low confidence and therefore human review.
- **Agent tool failure:** an escalation trigger. The claim moves to `IN_REVIEW` with the reason recorded.
- **Illegal status transition:** rejected by the gateway with an error the caller can act on.
- **Idempotency:** extraction runs are keyed by (document hash, model, prompt version, run index) and cached.

### 6.3 Testing (separate from evaluation)

- **Unit tests:** domain logic, state machine, rule checks, gates.
- **Adapter contract tests:** the same suite runs against the local and GCP adapters.
- **Integration tests:** Postgres via testcontainers.
- **LLM calls in CI:** recorded once and replayed, so tests are deterministic and free. Live model calls happen only in eval runs.
- **Evals:** held-out synthetic sets with metric thresholds. These become the CI gate in Phase 7.
- **UI:** one Playwright end-to-end test.

### 6.4 Security

- **Gateway roles:**
  - `core_agent`: read claim, search policy, get risk score, record recommendation.
  - `coverage_specialist`: read-only.
  - `reviewer`: decide.
  - `auditor`: read-only, PII masked.
  - `admin`.
- **PII:** fields are tagged and treated as real even though the data is synthetic. They are masked in logs and for restricted roles.
- **Secrets:** `.env` locally (gitignored); Secret Manager on GCP.
- **Credentials:** each service has its own least-privilege credentials.

### 6.5 Observability

- OpenTelemetry traces that follow one claim across all services.
- Structured JSON logs.
- Tokens, cost and latency recorded for every LLM call and summed per claim. This is the source of the cost-per-claim measure.

---

## 7. Decisions and rationale

Each decision below becomes an ADR when the corresponding phase starts.

| # | Decision | Alternatives considered | Why |
|---|---|---|---|
| D1 | Property only: US HO-3 water damage | Motor; property + motor | Coverage depends on clauses and exclusions, which gives retrieval and the specialist agent real work. Motor coverage is usually trivial. Both lines would double the data and eval work. |
| D2 | US market | UK escape of water; EU; generic | User preference. HO-3 conventions are well documented. |
| D3 | Agent proposes route + coverage | Triage only; + reserve; full settlement | Uses every module without becoming a payment engine. Ground truth is easy to define. |
| D4 | Pain = freeze surge + inconsistent exclusion calls | Consistency only; cycle time | A vivid story that justifies the straight-through vs. escalate design. |
| D5 | Truth-first hybrid synthetic data | LLM-written docs; templates only | Exact ground truth. Avoids grading an LLM extractor against LLM-written labels. |
| D6 | Photos in v1 with simple labels | Defer; none | Multimodal from the start, limited to labels we can generate reliably. |
| D7 | Straight-through + sampled QA; denials always human | One-click approval for everything | Biggest surge relief. The QA sample feeds monitoring. |
| D8 | Local-first, GCP on demand | Always-on GCP; free tier only | Low cost, a one-command local run, cheap CI. |
| D9 | Modular monolith with ports and adapters + explicit state machine | Microservices; workflow engine (Temporal) | Makes the local/GCP swap a config change and gives auditability without an extra engine. Temporal remains a documented alternative. |
| D10 | Postgres for OLTP, Iceberg lakehouse for OLAP | Lakehouse only; lakehouse + KV lock store | The live workflow needs transactions, locks and millisecond reads. Iceberg commits are slow and conflict under small concurrent writes. |
| D11 | Python claims-gateway (FastMCP + FastAPI) | TypeScript MCP server | One backend language and shared Pydantic models with no code generation, which leaves more learning time for agents and data. TypeScript is kept for the UI. |
| D12 | Routing gates enforced in the gateway, not the LLM | Agent decides the route | Deterministic and testable. A prompt-injected agent cannot force a straight-through route. |
| D13 | Postgres `SKIP LOCKED` as the work queue | Pub/Sub, Celery | No extra infrastructure. Queue depth is directly observable. |

### Deviations from `docs/initial_build_ideas.md`

- **Module 2:** the governed data layer is no longer "the single place every pipeline and agent writes to." Postgres is the operational store, and the lakehouse is the governed analytical layer.
- **Module 6:** the MCP server is Python, not TypeScript. TypeScript is used for the review UI only.

---

## 8. Open questions for later module specs

- How the vector store is chosen (Module 3 ADR): BigQuery vector search vs. a dedicated service, decided with cost and latency numbers.
- Exact critical-field list and the normalisation rules used for accuracy matching (Phase 1 / Module 1 spec).
- The $ threshold for straight-through and the fraud-score threshold (set from data in Phases 2 and 5).
- Model choices per role (extractor, judge, agent) and the routing experiment design (Module 9).
- Which React framework to use for the UI (Phase 1 plan).
