# GCP infrastructure

Creates what the `infra/k8s/overlays/gcp` overlay expects: a GKE Autopilot cluster, an Artifact
Registry repository, Cloud SQL for Postgres 17 (private IP), a Cloud Storage bucket for raw
documents, and one workload service account bound to the cluster through Workload Identity.
CI runs `terraform fmt -check` and `terraform validate`; nothing here has been applied yet.

## Deploy

```bash
# One-off: private service access so Cloud SQL can take a private IP in the default network
gcloud compute addresses create google-managed-services-default --global \
  --purpose=VPC_PEERING --prefix-length=16 --network=default
gcloud services vpc-peerings connect --service=servicenetworking.googleapis.com \
  --ranges=google-managed-services-default --network=default

terraform -chdir=infra/terraform init
terraform -chdir=infra/terraform apply -var project_id=<project-id>

# Images
REGISTRY=$(terraform -chdir=infra/terraform output -raw registry)
gcloud auth configure-docker "${REGISTRY%%/*}"
docker build -f Dockerfile.python -t "$REGISTRY/claims-python:v1" . && docker push "$REGISTRY/claims-python:v1"
docker build -t "$REGISTRY/claims-ui:v1" services/review_ui && docker push "$REGISTRY/claims-ui:v1"

# Cluster access, secrets and manifests
gcloud container clusters get-credentials claims-autopilot --region europe-west1
kubectl create secret generic claims-secrets \
  --from-literal=DATABASE_URL="postgresql://claims:$(terraform -chdir=infra/terraform output -raw db_password)@localhost:5432/claims" \
  --from-literal=ANTHROPIC_API_KEY=... --from-literal=OPENAI_API_KEY=...
sed -i '' "s/PROJECT_ID/<project-id>/g" infra/k8s/overlays/gcp/*.yaml
kubectl apply -k infra/k8s/overlays/gcp
```

Gemini and embeddings run through Vertex AI with the workload identity, so no Google API key is
needed in the cluster. Claude and OpenAI keep their API keys.

## Tear down

```bash
kubectl delete -k infra/k8s/overlays/gcp
terraform -chdir=infra/terraform destroy -var project_id=<project-id>
```
