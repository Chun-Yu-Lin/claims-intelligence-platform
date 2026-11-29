# Phase 4: Platform and GCP

- **Status:** Implemented
- **Builds on:** [`claims-platform-domain-architecture-design.md`](claims-platform-domain-architecture-design.md) (the domain spec) and Phases 0–3.
- **Scope:** a lean version of domain-spec Phase 4. Container images, Kubernetes manifests proven on a local cluster, Terraform for GCP, GCP adapters for storage and Gemini, and a CI eval gate. Nothing is deployed to GCP in this phase: there's no project yet, so the GCP pieces are written and validated, not applied.

---

## 1. Goals

1. The whole stack runs on Kubernetes locally (kind) with one command, and a smoke test proves claims flow end to end.
2. A Kustomize `gcp` overlay and Terraform describe the same system on GKE Autopilot, and CI validates both.
3. A `RUNTIME=local|gcp` switch selects Cloud Storage and Vertex AI Gemini, with the storage adapter contract-tested on an emulator.
4. CI fails a change that regresses an eval metric or changes a report without updating it.

**Non-goals:**
- applying Terraform or deploying to GCP (no project yet);
- staging and prod overlays (one `gcp` overlay);
- a deploy workflow, Secret Manager, a service mesh, autoscaling tuning;
- Claude through Vertex (Claude and OpenAI keep their API keys);
- making the dataset render identically on Linux and macOS (the dataset is committed instead).

## 2. Images

- **`Dockerfile.python`** stays the one image for every Python service and job. It now also copies `data/synth/v2`, so the seed job needs no volume.
- **`services/review_ui/Dockerfile`** builds the static bundle with `VITE_GATEWAY_URL=""` (same-origin calls) and serves it from `nginx`.
  - nginx proxies `/api` and `/agent` to the gateway; `GATEWAY_UPSTREAM` defaults to `http://gateway:8000`.
  - The same image works in Compose and Kubernetes, and Compose keeps exposing the UI on port 5173.

## 3. Kubernetes (`infra/k8s/`)

**`base/`:**
- **Deployments:** `claims-gateway` (with a Service on port 8000), `trust-worker`, `agent-service`, `review-ui` (with a Service on port 80).
- **Jobs:** `migrate` and `seed`. The seed job ingests 20 dev claims, as Compose does.
- **Configuration:** a `claims-config` ConfigMap (database URL, object-store root, runtime, gateway URLs), and a `claims-secrets` Secret referenced by name but never committed (`GOOGLE_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, gateway tokens).
- Readiness and liveness probes on the gateway (`/healthz`) and the UI, and small resource requests on every container.

**`overlays/local/` (kind):**
- a Postgres StatefulSet with its Service;
- a PVC for the object store, shared by `seed` and `trust-worker`;
- images referenced as `claims-python:dev` and `claims-ui:dev` with `imagePullPolicy: Never`;
- a NodePort for the UI.

**`overlays/gcp/`:**
- a Cloud SQL Auth Proxy sidecar on the gateway and trust worker, so `DATABASE_URL` points at `localhost`;
- `RUNTIME=gcp` with the bucket, project and location in the ConfigMap;
- Artifact Registry image names;
- one Kubernetes service account annotated for Workload Identity.

**Make targets:**
- `make k8s-up`: create the kind cluster `claims`, build and `kind load` both images, create `claims-secrets` from `.env`, apply `overlays/local`, and wait for the `seed` job.
- `make k8s-smoke`: wait until no claim is in `RECEIVED`, `EXTRACTED`, `CHECKED` or `AGENT_REVIEWED` and all 20 exist, then print the status counts. It fails after a timeout.
- `make k8s-down`: delete the cluster.

## 4. Terraform (`infra/terraform/`)

- **Resources:** a GKE Autopilot cluster, an Artifact Registry Docker repository, Cloud SQL for Postgres 17 (the smallest tier, with a `claims` database and user), a GCS bucket for raw documents, and a Google service account for the workloads.
- **Roles for the workload service account:** `roles/storage.objectAdmin` on the bucket, `roles/aiplatform.user`, and `roles/cloudsql.client`, bound to the Kubernetes service account through Workload Identity.
- **Variables:** `project_id`, `region` (default `europe-west1`) and `name_prefix`. Outputs feed the `gcp` overlay.
- **Checks:** `terraform fmt -check` and `terraform validate` (after `init -backend=false`), with no credentials. The README documents `apply` and `destroy` for when a project exists.

## 5. GCP adapters

- **Settings:** `runtime: Literal["local", "gcp"] = "local"`, plus `gcp_project`, `gcp_location` (default `europe-west1`) and `gcs_bucket`.
- **`GcsObjectStore`** (`google-cloud-storage`) implements `ObjectStore` with `gs://<bucket>/<key>` URIs.
  - A shared contract test runs the same cases against `LocalObjectStore` and against `GcsObjectStore` on fake-gcs-server (testcontainers, integration-marked): round trip, overwrite, missing key, URI format.
- **Vertex Gemini:** `GeminiLLMClient.from_vertex(project, location, *, timeout_s)` and `GeminiEmbedder.from_vertex(project, location)` build the same google-genai client with `vertexai=True`.
  - When `runtime == "gcp"`, the factory uses them for `gemini-` models, and the gateway uses them for the policy index.
  - Cassette keys don't change.
- **Ingest and the worker** build their object store through a small `build_object_store(settings)` factory.
- **Cloud SQL** needs no code: the `gcp` overlay points `DATABASE_URL` at the proxy.

## 6. CI eval gate and new jobs

- **The dataset is committed.** `.gitignore` keeps ignoring `data/` except `data/synth/v2/`. CI replays exactly the bytes the cassettes were recorded on and never runs `make synth`.
- **`claims_evals.gate`** (`uv run eval-gate`) reads the committed report JSONs and fails when a metric misses its target:

  | Report | Metric | Target |
  |---|---|---|
  | `phase2b-extraction-test` | clean / messy critical-field accuracy | ≥95% / ≥90% |
  | `phase2b-calibration-test` | ECE | ≤0.05 |
  | `phase3-retrieval` | recall@5 | ≥90% |
  | `phase3-agent-test` | citation accuracy | ≥90% |
  | `phase3-agent-test` | wrong auto-routes | ≤2% |

- **New CI jobs:**
  - **`eval-gate`:** `make eval-reports`, then `git diff --exit-code evals/reports`, then `uv run eval-gate`. A prompt or model change without new recordings fails with a cassette miss, by design: CI never makes paid calls.
  - **`infra`:** `terraform fmt -check` and `validate`, `kubectl kustomize` for both overlays, and kubeconform with the strict and ignore-missing-schemas flags.
  - **`images`:** build both images without pushing.

## 7. Testing

- **Object store:** the contract test passes against both adapters (GCS on the emulator).
- **Factory:** with `runtime="gcp"`, the factory builds Vertex clients for Gemini, while Claude and OpenAI still need their keys.
- **Gate:** the threshold logic is tested on fixture report dicts (pass, each kind of miss, missing report).
- **Kubernetes:** `make k8s-up && make k8s-smoke` runs once locally. In CI, only the rendered manifests are validated.

## 8. Decisions (ADRs)

- **ADR 0008: Kubernetes on GKE Autopilot, proven on kind.** Why Autopilot over Standard GKE and Cloud Run; one overlay per runtime; Workload Identity; the Cloud SQL proxy sidecar.
- **ADR 0009: commit the evaluation dataset.** The PDFs render differently on Linux and macOS (fallback fonts), so CI replays a committed copy rather than regenerating it. The repo grows by about 30 MB once.

## 9. Done when

1. `make k8s-up && make k8s-smoke` settles 20 claims on kind.
2. CI is green with the `eval-gate`, `infra` and `images` jobs. A deliberately broken threshold makes `eval-gate` fail; that's shown once and reverted.
3. The GCS contract test passes on the emulator, and the factory builds Vertex clients under `runtime="gcp"`.
4. The domain spec's Phase 4 row and the README are updated, and ADRs 0008 and 0009 are written.
5. `make lint && make test && make ui-test` pass.
