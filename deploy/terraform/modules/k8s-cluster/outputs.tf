output "kubeconfig" {
  description = "Kubeconfig for the cluster"
  value       = null_resource.cluster_placeholder.id
  sensitive   = true
}

output "cluster_endpoint" {
  description = "API endpoint of the cluster"
  value       = "https://cluster.example.internal:6443"
}
