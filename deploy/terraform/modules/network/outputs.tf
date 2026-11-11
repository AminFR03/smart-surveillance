output "network_id" {
  description = "ID of the created network"
  value       = null_resource.network_placeholder.id
}

output "subnet_ids" {
  description = "IDs of created subnets"
  value       = ["subnet-1", "subnet-2"]
}
