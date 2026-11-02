# Storage module
variable "name_prefix" {
  type = string
}

variable "region" {
  type = string
}

resource "null_resource" "storage_placeholder" {
  triggers = {
    name   = var.name_prefix
    region = var.region
  }
}
