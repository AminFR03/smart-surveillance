# Autorise l'IP publique actuelle de ce PC pour l'administration de la VM Azure
# (kubectl / ArgoCD / pgAdmin via port-forward sur le port 6443, et SSH sur le port 22).
# A relancer quand on change de reseau (maison, ecole, partage de connexion...).
# Le dashboard, Grafana et le bridge MQTT n'en ont pas besoin : ils sont publics.
#
#   powershell -ExecutionPolicy Bypass -File scripts\allow-my-ip.ps1
#
# Note : Terraform garde son propre admin_ip_cidr. Au prochain "terraform apply",
# passer la meme IP (-var "admin_ip_cidr=<ip>/32") pour ne pas revenir a l'ancienne.
param(
    [string]$ResourceGroup = "smart-surveillance-rg",
    [string]$Nsg = "smart-surveillance-nsg"
)
$ErrorActionPreference = "Stop"

$ip = (Invoke-RestMethod https://api.ipify.org -TimeoutSec 15).Trim()
Write-Host "IP publique de ce PC : $ip"

$rules = az network nsg rule list -g $ResourceGroup --nsg-name $Nsg `
    --query "[?destinationPortRange=='22' || destinationPortRange=='6443'].name" -o tsv
if (-not $rules) { throw "Regles SSH / 6443 introuvables dans $Nsg (az login fait ?)" }

foreach ($rule in $rules) {
    az network nsg rule update -g $ResourceGroup --nsg-name $Nsg -n $rule `
        --source-address-prefixes "$ip/32" -o none
    Write-Host "  $rule -> autorise pour $ip/32"
}
Write-Host "C'est bon. Attendre ~30 s, puis kubectl / pgAdmin / SSH marchent depuis ce reseau."
