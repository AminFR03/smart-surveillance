resource "azurerm_network_interface" "this" {
  name                = "${var.name_prefix}-nic"
  location            = var.azure_location
  resource_group_name = var.resource_group_name

  ip_configuration {
    name                          = "internal"
    subnet_id                     = var.subnet_id
    private_ip_address_allocation = "Dynamic"
    public_ip_address_id          = var.public_ip_id
  }
}

resource "azurerm_linux_virtual_machine" "this" {
  name                = "${var.name_prefix}-vm"
  resource_group_name = var.resource_group_name
  location            = var.azure_location
  size                = var.vm_size
  admin_username      = "azureuser"

  network_interface_ids = [
    azurerm_network_interface.this.id,
  ]

  admin_ssh_key {
    username   = "azureuser"
    public_key = var.ssh_public_key
  }

  os_disk {
    caching              = "ReadWrite"
    storage_account_type = "Standard_LRS"
    disk_size_gb         = 30
  }

  source_image_reference {
    publisher = "Canonical"
    offer     = "ubuntu-24_04-lts"
    sku       = "server"
    version   = "latest"
  }

  custom_data = base64encode(<<-EOF
    #!/bin/bash
    set -euo pipefail
    apt-get update -y
    apt-get install -y curl
    curl -sfL https://get.k3s.io | INSTALL_K3S_EXEC="--tls-san ${var.public_ip_address} --write-kubeconfig-mode 644" sh -
  EOF
  )

  # custom_data ne sert qu'au 1er démarrage et Azure ne le renvoie pas (ex. après un import) :
  # sans ceci, Terraform voudrait recréer la VM (et K3s) pour rien.
  lifecycle {
    ignore_changes = [custom_data]
  }
}

# Arrêt automatique chaque soir : une VM arrêtée (désallouée) ne consomme plus le crédit
# Azure for Students (il reste le disque et l'IP, ~5 $/mois). Rallumer : az vm start.
resource "azurerm_dev_test_global_vm_shutdown_schedule" "this" {
  # Absent de certaines régions (ex. denmarkeast) : auto_shutdown_time = "" le désactive.
  count = var.auto_shutdown_time == "" ? 0 : 1

  virtual_machine_id    = azurerm_linux_virtual_machine.this.id
  location              = var.azure_location
  enabled               = true
  daily_recurrence_time = var.auto_shutdown_time
  timezone              = "W. Central Africa Standard Time"

  notification_settings {
    enabled = false
  }
}
