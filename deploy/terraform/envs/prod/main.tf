terraform {
  required_version = ">= 1.6"

  required_providers {
    null = {
      source  = "hashicorp/null"
      version = "~> 3.2"
    }
  }

  # Remote backend to be enabled with bucket & lock
  # backend "s3" {
  #   bucket = "smart-surveillance-tfstate"
  #   key    = "prod/terraform.tfstate"
  #   region = "eu-west-1"
  # }
}

module "network" {
  source      = "../../modules/network"
  name_prefix = var.name_prefix
  region      = var.region
}

module "k8s_cluster" {
  source      = "../../modules/k8s-cluster"
  name_prefix = var.name_prefix
  network_id  = module.network.network_id
  node_count  = var.node_count
  node_size   = var.node_size
}

module "storage" {
  source      = "../../modules/storage"
  name_prefix = var.name_prefix
  region      = var.region
}
