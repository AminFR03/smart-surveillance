variable "name_prefix" {
  description = "Prefix for all Azure resource names"
  type        = string
  default     = "smart-surveillance"
}

variable "azure_location" {
  description = "Azure region"
  type        = string
  # Azure for Students : seules 5 régions sont permises. En francecentral, seules les tailles v7
  # sont proposées et leur quota est à 0. denmarkeast propose la série Basv2 avec 10 vCPU de quota.
  default = "denmarkeast"
}

variable "vm_size" {
  description = "Azure VM size (B2as_v2 = 2 vCPU AMD, 8 GB RAM, burstable)"
  type        = string
  default     = "Standard_B2as_v2"
}

variable "auto_shutdown_time" {
  description = "Daily automatic stop (deallocate) time, HHMM, Tunis time. Saves the student credit."
  type        = string
  # Vide = pas d'arrêt automatique : Microsoft.DevTestLab/schedules n'existe pas en denmarkeast.
  # Penser à arrêter la VM à la main (output vm_stop_command).
  default = ""
}

variable "subscription_id" {
  description = "Azure subscription ID (az account show --query id -o tsv)"
  type        = string
}

variable "admin_ip_cidr" {
  description = "Your public IP in CIDR notation for SSH and kubectl access (e.g. 1.2.3.4/32). No default: never open SSH to the whole internet."
  type        = string

  validation {
    condition     = can(cidrhost(var.admin_ip_cidr, 0)) && var.admin_ip_cidr != "0.0.0.0/0"
    error_message = "admin_ip_cidr must be your own IP, e.g. 41.226.1.2/32 (not 0.0.0.0/0)."
  }
}

variable "ssh_public_key" {
  description = "SSH public key for the azureuser VM admin account"
  type        = string
}
