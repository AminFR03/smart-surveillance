output "vm_id" {
  value = azurerm_linux_virtual_machine.this.id
}

output "cluster_endpoint" {
  value = "https://${var.public_ip_address}:6443"
}
