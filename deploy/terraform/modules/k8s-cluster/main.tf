# Kubernetes cluster module
variable "name_prefix" {
  type = string
}

variable "network_id" {
  type = string
}

variable "node_count" {
  type    = number
  default = 2
}

variable "node_size" {
  type    = string
  default = "standard"
}

resource "null_resource" "cluster_placeholder" {
  triggers = {
    name       = var.name_prefix
    network_id = var.network_id
    node_count = var.node_count
  }
}
