output "cluster_name" {
  value = google_container_cluster.autopilot.name
}

output "registry" {
  value = "${var.region}-docker.pkg.dev/${var.project_id}/${google_artifact_registry_repository.images.repository_id}"
}

output "sql_connection_name" {
  value = google_sql_database_instance.pg.connection_name
}

output "bucket" {
  value = google_storage_bucket.raw.name
}

output "workload_service_account" {
  value = google_service_account.workload.email
}

output "db_password" {
  value     = random_password.db.result
  sensitive = true
}
