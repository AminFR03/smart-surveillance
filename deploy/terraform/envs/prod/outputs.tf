output "cluster_endpoint" {
  description = "Kubernetes API endpoint"
  value       = module.k8s_cluster.cluster_endpoint
}

output "bucket_name" {
  description = "MinIO / object storage bucket"
  value       = module.storage.bucket_name
}
