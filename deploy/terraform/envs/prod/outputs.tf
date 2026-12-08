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
  value       = "ssh -i $HOME/.ssh/smart-surveillance azureuser@${module.network.public_ip_address}"
}

output "kubeconfig_fetch_command" {
  description = "PowerShell command to fetch the K3s kubeconfig (K3s writes it ~2 min after the VM starts)"
  value       = "ssh -i $HOME/.ssh/smart-surveillance azureuser@${module.network.public_ip_address} 'sudo cat /etc/rancher/k3s/k3s.yaml' | ForEach-Object { $_ -replace '127.0.0.1','${module.network.public_ip_address}' } | Set-Content -Encoding ascii $HOME/.kube/smart-surveillance.yaml"
}

output "tfstate_storage_account" {
  description = "Azure Storage Account for remote Terraform state"
  value       = module.storage.storage_account_name
}

output "vm_start_command" {
  description = "Start the VM again after the nightly automatic stop"
  value       = "az vm start -g ${module.network.resource_group_name} -n ${var.name_prefix}-vm"
}

output "vm_stop_command" {
  description = "Stop (deallocate) the VM to save the student credit"
  value       = "az vm deallocate -g ${module.network.resource_group_name} -n ${var.name_prefix}-vm"
}
