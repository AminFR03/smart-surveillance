variable "name_prefix" {
  description = "Prefix for all resource names"
  type        = string
  default     = "smart-surveillance"
}

variable "region" {
  description = "Cloud region to deploy to"
  type        = string
  default     = "eu-west-1"
}

variable "node_count" {
  description = "Number of worker nodes"
  type        = number
  default     = 2
}

variable "node_size" {
  description = "VM size / instance type for worker nodes"
  type        = string
  default     = "standard"
}
