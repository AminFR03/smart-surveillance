terraform {
  required_version = ">= 1.6"

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }

  # Remote backend — uncomment after creating the storage account & container (or pass -backend-config)
  # backend "azurerm" {
  #   resource_group_name  = "smart-surveillance-rg"
  #   storage_account_name = "smartsurveillancetfstate"
  #   container_name       = "tfstate"
  #   key                  = "prod.terraform.tfstate"
  # }
}

provider "azurerm" {
  features {}
  # Avec `az login`, l'abonnement actif est utilisé (az account show).
  subscription_id = var.subscription_id
}

module "network" {
  source         = "../../modules/network"
  name_prefix    = var.name_prefix
  azure_location = var.azure_location
  admin_ip_cidr  = var.admin_ip_cidr
}

module "k8s_cluster" {
  source              = "../../modules/k8s-cluster"
  name_prefix         = var.name_prefix
  azure_location      = var.azure_location
  resource_group_name = module.network.resource_group_name
  subnet_id           = module.network.subnet_id
  public_ip_id        = module.network.public_ip_id
  public_ip_address   = module.network.public_ip_address
  vm_size             = var.vm_size
  ssh_public_key      = var.ssh_public_key
  auto_shutdown_time  = var.auto_shutdown_time
}

module "storage" {
  source              = "../../modules/storage"
  name_prefix         = var.name_prefix
  azure_location      = var.azure_location
  resource_group_name = module.network.resource_group_name
}
