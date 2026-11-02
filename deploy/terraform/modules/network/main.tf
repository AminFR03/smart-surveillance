# Network module - create VPC / Subnet for the cluster
variable "name_prefix" {
  description = "Prefix for resource names"
  type        = string
}

variable "region" {
  description = "Cloud region"
  type        = string
}

resource "null_resource" "network_placeholder" {
  triggers = {
    name   = var.name_prefix
    region = var.region
  }
}
