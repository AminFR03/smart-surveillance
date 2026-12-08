variable "name_prefix" {
  description = "Prefix for all Azure network resources"
  type        = string
}

variable "azure_location" {
  description = "Azure region"
  type        = string
}

variable "admin_ip_cidr" {
  description = "CIDR allowed for SSH (22) and the Kubernetes API (6443), e.g. 1.2.3.4/32"
  type        = string
}
