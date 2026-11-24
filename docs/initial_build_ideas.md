# Claims Intelligence Platform: Build Spec

## Overview

A claims intake and triage platform for property and motor insurance, built as one repository of ten modules on a shared governed data layer. Claim documents go in, a trust layer extracts and scores structured facts, an agent reviews each claim through typed tools, and a person approves or overrides the result.

Flow: claim packet, extraction with confidence, governed Iceberg tables in BigQuery, agent and MCP tools, review UI, with evaluation and monitoring across every step.

Stack: Python (pipelines, agents, ML), TypeScript (MCP server, web UI), GCP (Vertex AI, BigQuery, Cloud Storage, GKE), Iceberg, PySpark, dbt, Docker, Terraform, GitHub Actions. Everything is built from scratch on synthetic data.

## Scenario and success measures

The workflow is redesigned around five measures that are fixed before any code is written.

- **Documents:** synthetic claim packets (claim form, adjuster notes, repair estimates or invoices, policy wording) with known ground truth, plus a mock legacy claims database that is messy by design (duplicates, inconsistent codes, missing keys).
- **Measures:** handling time per claim, field-level extraction accuracy, share of claims auto-routed vs. escalated, cost per claim, decision consistency across runs and reviewers.
- **Targets:** a numeric target for each measure, written down first and reported against at the end.
- **Workflow redesign:** an as-is vs. to-be map showing which steps are automated, which stay human, and where the review checkpoint sits.

## Module 1: Document intelligence and trust layer

This module turns messy claim documents into typed fields whose reliability is measured, not assumed.

- **Schema:** Pydantic models for claims, parties, amounts, dates, and policy references.
- **Model adapters:** Gemini (Vertex AI) and Claude behind one interface, with versioned prompts.
- **Messy inputs:** scans, mixed layouts, missing and conflicting fields.
- **Confidence:** run each extraction N times and score every field by agreement across runs.
- **Sense checks:** deterministic rules (totals add up, dates in order, amounts in a plausible range) plus an LLM check, each returning a flag and a reason.
- **Review routing:** low confidence or any flag sends the field to the review queue.

Done when accuracy and calibration are measured on a held-out synthetic set and the routing thresholds are justified by those results.

## Module 2: Governed data layer

This module is the single place every pipeline and agent reads from and writes to, with access control and lineage built in.

- **Zones:** raw files in Cloud Storage, curated entities as Iceberg tables queryable from BigQuery.
- **Entity model:** an ERD covering claims, policies, parties, documents, extractions, and decisions.
- **Legacy migration:** the mock legacy claims database is mapped into the Iceberg model, with a schema mapping document and a reconciliation report (row counts, checksums, rejected records and why).
- **PySpark batch job:** deduplication, reconciliation against extracted facts, and fraud-feature computation, with a tuning note on partitioning, shuffle, and file sizes.
- **dbt:** staging to marts, with tests and generated docs.
- **Governance:** catalog entries, lineage, metadata, and column-level access control with policy tags on PII.
- **Data contracts:** schema, freshness, and ownership agreed between pipelines and consumers.
- **Streaming:** not built; an ADR compares batch and streaming for this workload.

Done when a new claim flows from raw to curated with lineage visible and PII masked for a restricted role.

## Module 3: Retrieval over policy wordings

This module lets the agent answer coverage questions from the actual clauses, with citations, and refuse when no clause applies.

- **Corpus:** synthetic policy wordings with clauses, exclusions, and endorsements.
- **Retrieval:** chunking by clause structure, hybrid keyword and vector search, answers that cite clause identifiers.
- **Vector store:** BigQuery vector search vs. a dedicated service, decided in an ADR with cost and latency numbers.
- **Evaluation:** recall@k, answer groundedness, citation accuracy, and correct refusal when nothing applies.

Done when the evaluation set shows retrieval and groundedness results per query type, including failure cases.

## Module 4: Fraud-risk model

This module adds a classic ML signal to the agent's decision and connects the data layer to an ML platform.

- **Training:** a tabular model on Vertex AI, trained from the curated claims tables using features from the Spark job.
- **Method:** a simple baseline first, cross-validation, calibration, and a threshold chosen from the cost of false alarms vs. missed fraud.
- **Serving:** registered in the model registry, deployed behind an endpoint, and exposed to the agent as a tool.
- **Monitoring:** input drift and score distribution tracked over time.
- **Explainability:** the top contributing features per claim are shown in the review UI.

Done when the model is reachable through the agent, its calibration is reported, and drift monitoring has a baseline.

## Module 5: Agent layer

This module is a claims-review agent that proposes a decision with reasons and evidence, and hands off to a person whenever it should.

- **Core agent (ADK):** reads the extracted claim, retrieves policy clauses, calls the risk model, and proposes a decision with cited evidence.
- **Tools over MCP:** all data access goes through the TypeScript MCP server (Module 6), never directly to storage.
- **Specialist agent over A2A:** a separate coverage-check service with its own prompt and tools returns a structured opinion; the core agent reconciles disagreements and escalates when they persist.
- **Sessions and memory:** multi-turn case handling, including reviewer overrides remembered within a case.
- **Human in the loop:** escalation on low confidence, high claim amount, fraud score above threshold, or tool failure.
- **Guardrails:** prompt injection hidden in documents, PII handling, and least-privilege tool scoping, mapped to OWASP LLM risks, each backed by a test case.

Done when the agent completes the scripted scenario set end to end and every escalation path is exercised by a test.

## Module 6: TypeScript layer

This module gives the agent a controlled interface to the data and gives reviewers a place to work.

- **MCP server:** typed tools over the governed data (get claim, search policy, get risk score, record decision), with role-based access, input validation, and an audit log of every call.
- **Web UI:** review queue, per-field confidence with evidence highlighting, the agent's reasoning, and approve or override with a required reason.
- **Tests:** unit and integration tests for each tool, contract tests against the Python agent, and one end-to-end UI test.

Done when a reviewer can open a flagged claim, see why it was flagged, and record a decision that lands in the curated tables with an audit trail.

## Module 7: Evaluation and observability

This module proves the system works, and keeps proving it after release.

- **Suites:** extraction accuracy and calibration; retrieval and groundedness; agent trajectory, tool-call accuracy, and task success; safety (injection, PII leakage, unauthorized tool use).
- **LLM judge:** validated against human labels on a sample, with the agreement rate reported.
- **Model-upgrade regression:** the same sets run on two model versions, with a diff report of what improved and what broke.
- **CI gate:** the pipeline fails when a metric drops below its threshold.
- **Production monitoring:** a scheduled canary on a fixed set, drift detection against a baseline, dashboards for accuracy proxies, cost, latency, and escalation rate, and an alert that opens an issue on regression.

Done when one change that degrades quality is caught by the CI gate and one drift event is caught by the canary, both demonstrated.

## Module 8: Platform and delivery

This module makes the system deployable, repeatable, and safe to operate.

- **Containers:** one Docker image per service.
- **Kubernetes:** GKE deployment with Helm or Kustomize, plus separate staging and production configuration.
- **Infrastructure as code:** Terraform for projects, IAM, storage, BigQuery datasets, and the cluster.
- **CI/CD:** GitHub Actions running tests, then the evaluation gate, then build and deploy.
- **Security:** secrets in a secret manager and least-privilege service accounts.
- **Observability:** structured logs and traces that follow a request across the agent and the MCP server.
- **Azure portability note (documentation only):** maps each component to an Azure equivalent (AKS, Azure OpenAI, Blob or ADLS, Entra ID, AI Search) and lists what would change.

Done when a merge to main deploys to staging through the full pipeline, including the evaluation gate.

## Module 9: Cost model and business case

This module ties the architecture to money and to the success measures set at the start.

- **Cost model:** cost per claim across tokens, compute, storage, and reviewer time.
- **Model routing:** an experiment sending easy fields to a small model and hard fields to a large one, with a cost vs. accuracy curve.
- **Comparison:** the automated flow against the manual process, using the scenario's success measures.
- **Value summary:** a one-page note covering time saved times volume, error-rate change, and the assumptions behind the payback estimate.

Done when every number in the value summary traces back to a measured result or a stated assumption.

## Module 10: Documentation and enablement

This module makes the work understandable and reusable by people who did not build it.

- **README:** a results table (accuracy, calibration, cost per claim, model-upgrade comparison) and a one-command local run.
- **C4 diagrams:** context, container, and component views (trust layer), plus a deployment view for monitoring, modeled in Structurizr DSL and published on GitHub Pages.
- **ADRs:** multi-run agreement vs. self-reported confidence, Iceberg vs. native tables, batch vs. streaming, vector-store choice, model routing, and GKE vs. serverless.
- **Supporting docs:** workflow redesign, security and governance (threat model, data classification, access matrix), and a runbook.
- **Demo scripts:** an executive version centered on the business outcome and a technical version centered on architecture and failure modes.
- **Tutorial:** a walkthrough of one reusable piece, for example the confidence-scoring approach.

Done when someone outside the project can run the system, understand the main trade-offs, and find the evidence for every claim in the README.

## Notes

- **Product names change:** check current names and availability for the catalog, Iceberg support in BigQuery, and agent tooling, and substitute standard equivalents where a feature is not generally available.
- **Depth over breadth:** one repository and one story. Measured results and a written case study are worth more than the number of modules touched.
