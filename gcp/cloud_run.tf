terraform {
  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}
variable "project_id" { type = string }
variable "region" { type = string }
variable "image" { type = string }
variable "runtime_service_account" { type = string }
resource "google_cloud_run_v2_service" "demo" {
  project             = var.project_id
  name                = "kochi-transitops-demo"
  location            = var.region
  deletion_protection = false
  ingress             = "INGRESS_TRAFFIC_INTERNAL_ONLY"
  template {
    service_account = var.runtime_service_account
    scaling {
      min_instance_count = 0
      max_instance_count = 1
    }
    containers {
      image = var.image
      resources {
        limits = { cpu = "1", memory = "512Mi" }
      }
    }
  }
}
output "url" { value = google_cloud_run_v2_service.demo.uri }
