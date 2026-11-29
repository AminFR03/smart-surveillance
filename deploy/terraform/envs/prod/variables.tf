variable "name_prefix" {
  description = "Prefix for all Azure resource names"
  type        = string
  default     = "smart-surveillance"
}

variable "azure_location" {
  description = "Azure region"
  type        = string
  default     = "francecentral"
}

variable "vm_size" {
  description = "Azure VM size (B2s = 2 vCPU, 4 GB RAM)"
  type        = string
  default     = "Standard_B2s"
}

variable "admin_ip_cidr" {
  description = "Your public IP in CIDR notation for SSH access (e.g. 1.2.3.4/32)"
  type        = string
  default     = "0.0.0.0/0"
}

variable "ssh_public_key" {
  description = "SSH public key for the azureuser VM admin account"
  type        = string
}
