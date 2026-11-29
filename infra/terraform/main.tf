locals {
  services = [
    "aiplatform.googleapis.com",
    "artifactregistry.googleapis.com",
    "container.googleapis.com",
    "servicenetworking.googleapis.com",
    "sqladmin.googleapis.com",
    "storage.googleapis.com",
  ]
  # The Kubernetes service account in the gcp overlay (namespace default).
  workload_ksa = "serviceAccount:${var.project_id}.svc.id.goog[default/${var.name_prefix}-workload]"
}

resource "google_project_service" "apis" {
  for_each           = toset(local.services)
  service            = each.value
  disable_on_destroy = false
}

# GKE Autopilot: Google runs the nodes; Workload Identity is always on.
resource "google_container_cluster" "autopilot" {
  name                = "${var.name_prefix}-autopilot"
  location            = var.region
  enable_autopilot    = true
  deletion_protection = false
  depends_on          = [google_project_service.apis]
}

resource "google_artifact_registry_repository" "images" {
  repository_id = var.name_prefix
  location      = var.region
  format        = "DOCKER"
  depends_on    = [google_project_service.apis]
}

# Cloud SQL on a private IP in the default network (needs private service access, see README).
resource "random_password" "db" {
  length  = 24
  special = false
}

resource "google_sql_database_instance" "pg" {
  name                = "${var.name_prefix}-pg"
  region              = var.region
  database_version    = "POSTGRES_17"
  deletion_protection = false

  settings {
    tier    = "db-f1-micro"
    edition = "ENTERPRISE"
    ip_configuration {
      ipv4_enabled    = false
      private_network = "projects/${var.project_id}/global/networks/default"
    }
  }
  depends_on = [google_project_service.apis]
}

resource "google_sql_database" "claims" {
  name     = "claims"
  instance = google_sql_database_instance.pg.name
}

resource "google_sql_user" "claims" {
  name     = "claims"
  instance = google_sql_database_instance.pg.name
  password = random_password.db.result
}

resource "google_storage_bucket" "raw" {
  name                        = "${var.project_id}-claims-raw"
  location                    = var.region
  uniform_bucket_level_access = true
  force_destroy               = true
}

# One least-privilege identity for the workloads, bound to the Kubernetes service account.
resource "google_service_account" "workload" {
  account_id   = "${var.name_prefix}-workload"
  display_name = "Claims platform workloads"
}

resource "google_storage_bucket_iam_member" "workload_objects" {
  bucket = google_storage_bucket.raw.name
  role   = "roles/storage.objectAdmin"
  member = "serviceAccount:${google_service_account.workload.email}"
}

resource "google_project_iam_member" "workload_roles" {
  for_each = toset(["roles/aiplatform.user", "roles/cloudsql.client"])
  project  = var.project_id
  role     = each.value
  member   = "serviceAccount:${google_service_account.workload.email}"
}

resource "google_service_account_iam_member" "workload_identity" {
  service_account_id = google_service_account.workload.name
  role               = "roles/iam.workloadIdentityUser"
  member             = local.workload_ksa
  depends_on         = [google_container_cluster.autopilot]
}
