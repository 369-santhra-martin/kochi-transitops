# Optional private messaging topology. No IAM/public grants or API enablement.
resource "google_pubsub_topic" "mobility" {
  for_each                   = toset(["telemetry", "route-windows", "quarantine"])
  project                    = var.project_id
  name                       = "kochi-${each.key}"
  message_retention_duration = "86400s"
}
resource "google_pubsub_subscription" "reader" {
  for_each                   = google_pubsub_topic.mobility
  project                    = var.project_id
  name                       = "${each.value.name}-reader"
  topic                      = each.value.id
  ack_deadline_seconds       = 60
  message_retention_duration = "86400s"
  retry_policy {
    minimum_backoff = "10s"
    maximum_backoff = "600s"
  }
}
