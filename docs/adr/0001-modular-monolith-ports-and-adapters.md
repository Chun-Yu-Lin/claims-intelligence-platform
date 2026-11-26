# ADR 0001: Modular monolith with ports and adapters, plus an explicit claim state machine

- **Status:** Accepted
- **Spec decision:** D9

## Context
The platform must run fully on a laptop with one command (local-first, low budget) and also
on GCP (Cloud Storage, BigQuery, Vertex AI, Cloud SQL) for demos and staging. Claims move through
a regulated workflow, so every status change must be auditable.

## Options considered
1. Microservice per module: clear ownership, but many deployables, contracts and pipelines
   for a one-person project, and boundaries that are hard to justify (e.g. chunking as a service).
2. Workflow engine (Temporal / Cloud Workflows): durable retries and a strong audit story, but
   another heavy runtime to learn and operate, and it overlaps with ADK sessions.
3. Modular monolith: one shared library (`claims_core`) whose domain code depends only on
   interfaces ("ports") such as `ObjectStore` and `LLMClient`, with local and GCP "adapters";
   a few deployable services at the real boundaries (agent, specialist, gateway, UI, workers).

## Decision
Option 3, plus an explicit lifecycle state machine (`claims_core.domain.lifecycle`) whose
transitions are validated in code and recorded in `claim_status_events` in the same transaction.

## Consequences
- Swapping local and GCP backends is a configuration change, provable by adapter contract tests.
- The service boundaries we keep use standard protocols (MCP for agent tools, A2A between
  agents, REST for the UI), so each side can be replaced or tested on its own.
- Durable retries are ours to build: leases plus `FAILED` → retry in `ClaimRepository`.
  Temporal stays the documented upgrade path if retry logic grows.
