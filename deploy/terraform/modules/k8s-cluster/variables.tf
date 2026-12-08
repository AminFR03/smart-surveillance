variable "name_prefix" {
  description = "Prefix for VM resources"
  type        = string
}

variable "azure_location" {
  description = "Azure region"
  type        = string
}

variable "resource_group_name" {
  description = "Resource group name"
  type        = string
}

variable "subnet_id" {
  description = "Subnet ID for the VM NIC"
  type        = string
}

variable "public_ip_id" {
  description = "Public IP ID for the VM NIC"
  type        = string
}

variable "public_ip_address" {
  description = "Public IP address for K3s TLS SAN"
  type        = string
}

variable "vm_size" {
  description = "Azure VM size"
  type        = string
  default     = "Standard_B2s"
}

variable "ssh_public_key" {
  description = "SSH public key for azureuser"
  type        = string
}

variable "auto_shutdown_time" {
  description = "Daily automatic stop time (HHMM, W. Central Africa Standard Time = Tunis)"
  type        = string
}
