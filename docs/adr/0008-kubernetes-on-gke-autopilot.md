# ADR 0008: Run on Kubernetes (GKE Autopilot), proven locally on kind

- **Status:** Accepted
- **Spec decision:** Phase 4 spec §3–4

## Context
Docker Compose runs the stack on one machine. Phase 4 describes how it runs on GCP, without a
GCP project to deploy to yet, so the description has to be provable some other way.

## Options considered
1. Cloud Run services and jobs: the least to operate, but a different model from Compose (no
   long-running workers without workarounds) and nothing to run locally.
2. GKE Standard: full control, but node pools to size, patch and pay for while idle.
3. GKE Autopilot: Kubernetes with Google running the nodes and billing per pod.

## Decision
Option 3. One Kustomize base describes the workloads (gateway, trust worker, agent, UI, seed job)
and an overlay per runtime adapts it:
- `local` runs on kind with an in-cluster Postgres, a PVC for documents and locally loaded images.
  `make k8s-up && make k8s-smoke` proves the 20 seeded claims settle.
- `gcp` adds Cloud SQL Auth Proxy native sidecars, `RUNTIME=gcp` (Cloud Storage, Vertex AI
  Gemini) and a Kubernetes service account mapped to a Google one through Workload Identity, so
  no key files live in the cluster. Terraform creates the matching GCP resources.

`claims-migrate` runs as an init container in every pod that needs the schema; migrations take a
Postgres advisory lock, so concurrent runs are safe and no Job ordering is needed. The Secret is
listed before the ConfigMap in `envFrom`, so cluster settings win over any local `.env` value.

## Consequences
- The local cluster and the cloud share almost all their YAML, so a passing kind run is good
  evidence for the gcp overlay.
- The gcp overlay and Terraform are validated in CI (kubeconform, `terraform validate`) but have
  not been applied; the first apply may surface quota or networking details.
- One overlay per runtime, not staging and prod; Claude and OpenAI still need API keys in the
  cluster's Secret.
