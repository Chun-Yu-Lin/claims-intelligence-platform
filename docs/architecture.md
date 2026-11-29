# Architecture

Three [C4](https://c4model.com) views of the claims platform: who uses it and what it depends on
(context), the deployable parts (containers), and where they run (deployment). The full design is
in the [domain spec](specs/claims-platform-domain-architecture-design.md), and the decisions are
in [`adr/`](adr/).

## Context

```mermaid
flowchart TB
    policyholder["Policyholder or broker<br/><i>[person]</i><br/>Files a water-damage claim"]
    adjuster["Adjuster<br/><i>[person]</i><br/>Handles the claims the platform<br/>doesn't close on its own"]
    platform["Claims intelligence platform<br/><i>[software system]</i><br/>Extracts and scores facts, proposes a route<br/>and coverage position with cited clauses"]
    google["Google<br/><i>[external system]</i><br/>Gemini API or Vertex AI"]
    anthropic["Anthropic<br/><i>[external system]</i><br/>Claude API"]
    openai["OpenAI<br/><i>[external system]</i><br/>OpenAI API"]

    policyholder -- "Submits the claim documents" --> platform
    adjuster -- "Reviews claims sent to a person;<br/>approves or overrides recommendations" --> platform
    platform -- "Extraction votes, agent reasoning,<br/>policy embeddings" --> google
    platform -- "Extraction votes" --> anthropic
    platform -- "Extraction votes" --> openai
```

**How to read the arrows:** an arrow means "uses" or "sends data to", pointing from the side that
starts the interaction. The diagrams don't show the order of steps. For that, see the claim path
on the [walkthrough page](https://chun-yu-lin.github.io/claims-intelligence-platform/).

A claim closes without a person only when the agent proposes fast-track and full coverage, and
every deterministic gate passes. Denials and partial coverage always reach an adjuster, and 10% of
straight-through claims are sampled for QA.

## Containers

```mermaid
flowchart TB
    adjuster["Adjuster<br/><i>[person]</i>"]

    subgraph platform["Claims intelligence platform"]
        intake["Intake job<br/><i>[Python, claims-ingest]</i><br/>Stores each document and<br/>registers the claim"]
        ui["Review UI<br/><i>[React, nginx]</i><br/>Review queue, evidence, decisions"]
        gateway["Claims gateway<br/><i>[FastAPI + FastMCP]</i><br/>REST for the UI, MCP tools for the agent.<br/>Enforces the straight-through gates in code.<br/>In-memory policy index (NumPy cosine)"]
        worker["Trust worker<br/><i>[Python]</i><br/>Extraction by three-model vote,<br/>agreement scoring, rule checks"]
        agent["Agent service<br/><i>[Google ADK]</i><br/>Reviews a claim through MCP and<br/>records a recommendation"]
        db[("Postgres<br/><i>[database]</i><br/>Claims and statuses, extracted facts,<br/>checks, recommendations, history")]
        store[("Object store<br/><i>[local disk or Cloud Storage]</i><br/>Original PDFs and photos")]
    end

    subgraph providers["Model providers"]
        direction LR
        google["Google<br/><i>[external system]</i>"]
        anthropic["Anthropic<br/><i>[external system]</i>"]
        openai["OpenAI<br/><i>[external system]</i>"]
    end

    adjuster -- "Reviews and decides" --> ui
    ui -- "REST over /api" --> gateway
    agent -- "MCP: get_claim, search_policy,<br/>record_recommendation" --> gateway
    intake -- "Writes files" --> store
    intake -- "Registers claim and documents" --> db
    worker -- "Reads files" --> store
    worker -- "Writes facts and checks" --> db
    gateway -- "Reads and updates claims" --> db
    worker -- "Extraction votes, one per vendor<br/>[gemini-3.6-flash, claude-haiku-5-5, gpt-6-luna]" --> providers
    agent -- "Reasoning, Google<br/>[gemini-3.6-flash]" --> providers
    gateway -- "Query embeddings, Google<br/>[gemini-embedding-2]" --> providers
```

- **Files and records are kept apart.** The object store holds the original files, which are large
  and never change after intake. Postgres holds everything structured: claims and their status,
  each extracted fact with its agreement score, rule-check results, recommendations and status
  history. Each document row stores the file's URI and SHA-256 fingerprint, which ties every fact
  to the exact bytes it was read from.
- **One gateway for live data** ([ADR 0003](adr/0003-python-claims-gateway.md)): the agent and the UI
  never touch the database directly. The agent proposes and the gateway decides, so a model can't
  approve its own recommendation.
- **A modular monolith with ports and adapters** ([ADR 0001](adr/0001-modular-monolith-ports-and-adapters.md)):
  the services share `claims_core`, and storage and models sit behind ports. That is how the same
  code runs on local disk or GCS, and on the Gemini API or Vertex AI.
- **Cross-model voting** ([ADR 0006](adr/0006-cross-model-voting.md), with the cost review in
  [ADR 0010](adr/0010-voter-set-choice.md)) and an **in-memory policy index**
  ([ADR 0007](adr/0007-in-memory-policy-index.md)).

## Deployment

```mermaid
flowchart LR
    subgraph kind["Local: kind (overlays/local)"]
        k_apps["gateway, trust-worker, agent-service,<br/>review-ui, seed job"]
        k_pg[("Postgres<br/>StatefulSet")]
        k_pvc[("Documents<br/>PVC")]
        k_apps --> k_pg
        k_apps --> k_pvc
    end

    subgraph gcp["GCP: GKE Autopilot (overlays/gcp)"]
        g_apps["gateway, trust-worker, agent-service,<br/>review-ui, seed job"]
        g_proxy["Cloud SQL Auth Proxy<br/><i>[native sidecar]</i>"]
        g_sql[("Cloud SQL<br/>Postgres 17, private IP")]
        g_gcs[("Cloud Storage<br/>bucket")]
        g_vertex["Vertex AI<br/>Gemini + embeddings"]
        g_ar["Artifact Registry<br/>images"]
        g_apps --> g_proxy --> g_sql
        g_apps -- "Workload Identity" --> g_gcs
        g_apps -- "Workload Identity" --> g_vertex
        g_ar -. "pull" .-> g_apps
    end
```

The same Kustomize base runs in both places ([ADR 0008](adr/0008-kubernetes-on-gke-autopilot.md)).
The `local` overlay adds an in-cluster Postgres and a volume. The `gcp` overlay adds the Cloud SQL
proxy sidecars, `RUNTIME=gcp` and a Workload Identity service account, so pods hold no Google
keys. Claude and OpenAI keep their API keys in a Kubernetes Secret. The GCP side is written and
validated in CI but not yet applied.
