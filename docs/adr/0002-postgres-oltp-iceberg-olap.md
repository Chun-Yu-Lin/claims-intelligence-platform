# ADR 0002: Postgres for the live workflow, Iceberg lakehouse for analytics and governance

- **Status:** Superseded: the Iceberg lakehouse was dropped from scope, and Postgres is the only data store (domain spec D10)
- **Spec decision:** D10

## Context
The review workflow makes many small, concurrent writes that must be atomic: a status change
plus its audit event, a reviewer lock, a decision. Analytics, ML training, evals and governance
need cheap storage, columnar scans, time travel and open formats.

## Options considered
1. Lakehouse only (Iceberg via BigQuery/PyIceberg): one store, but every write is a snapshot
   commit (hundreds of ms to seconds), small writes create many tiny files that need compaction,
   and concurrent writers conflict with no row locks.
2. Lakehouse + small key-value store for locks: a compromise that splits the workflow state
   awkwardly across two systems.
3. Postgres as the operational system of record (OLTP) + Iceberg as the system of analysis
   (OLAP), connected by a batch export, with curated reference data published back (reverse ETL).

## Decision
Option 3. Postgres (Docker locally, Cloud SQL on GCP) holds live claims, status events,
extractions, recommendations, decisions and tool-call logs. Iceberg tables, queried by BigQuery
(DuckDB locally), hold the curated, governed, historical view.

## Consequences
- ACID transactions, row locks and `SKIP LOCKED` work queues come for free.
- One more store to run, and the lake lags behind live data until the next export.
- Deviates from the original idea of the lakehouse as "the single place everything writes":
  governance, lineage and PII policy tags apply on the lakehouse side.
