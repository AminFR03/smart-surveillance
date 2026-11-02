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
