output "public_ip" {
  description = "Public IP address of the K3s VM"
  value       = module.network.public_ip_address
}

output "cluster_endpoint" {
  description = "Kubernetes API endpoint"
  value       = module.k8s_cluster.cluster_endpoint
}

output "ssh_command" {
  description = "SSH command to connect to the VM"
  value       = "ssh azureuser@${module.network.public_ip_address}"
}

output "kubeconfig_fetch_command" {
  description = "Command to fetch K3s kubeconfig locally"
  value       = "scp azureuser@${module.network.public_ip_address}:/etc/rancher/k3s/k3s.yaml ./kubeconfig && sed -i 's/127.0.0.1/${module.network.public_ip_address}/g' ./kubeconfig"
}

output "tfstate_storage_account" {
  description = "Azure Storage Account for remote Terraform state"
  value       = module.storage.storage_account_name
}
