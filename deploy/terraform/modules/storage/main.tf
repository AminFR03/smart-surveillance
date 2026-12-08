# Les noms de comptes de stockage sont uniques dans tout Azure : on ajoute un suffixe
# aléatoire (fixé une fois pour toutes dans l'état Terraform).
resource "random_string" "suffix" {
  length  = 6
  upper   = false
  special = false
}

locals {
  sa_name = substr("${lower(replace(var.name_prefix, "/[^a-zA-Z0-9]/", ""))}${random_string.suffix.result}", 0, 24)
}

resource "azurerm_storage_account" "tfstate" {
  name                     = local.sa_name
  resource_group_name      = var.resource_group_name
  location                 = var.azure_location
  account_tier             = "Standard"
  account_replication_type = "LRS"
}

resource "azurerm_storage_container" "tfstate" {
  name                  = "tfstate"
  storage_account_id    = azurerm_storage_account.tfstate.id
  container_access_type = "private"
}
