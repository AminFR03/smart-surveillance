output "bucket_name" {
  description = "Name of the created storage bucket"
  value       = "${var.name_prefix}-alerts"
}

output "bucket_endpoint" {
  description = "Endpoint URL for the storage"
  value       = "https://storage.example.internal"
}
