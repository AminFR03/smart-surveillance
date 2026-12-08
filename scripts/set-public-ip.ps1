# Met l'IP publique de la VM dans tous les noms d'hôte sslip.io du déploiement
# (dashboard, api, minio, mqtt, grafana). sslip.io renvoie l'IP écrite dans le nom :
# dashboard.20.1.2.3.sslip.io -> 20.1.2.3. Pas de nom de domaine à acheter.
#
# Utilisation, après `terraform apply` :
#   .\scripts\set-public-ip.ps1 -Ip (terraform -chdir=deploy/terraform/envs/prod output -raw public_ip)
# puis commit + push : ArgoCD applique les nouveaux noms.
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^\d{1,3}(\.\d{1,3}){3}$')]
    [string]$Ip
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$files = @(
    "deploy/environments/prod/values-cloud-api.yaml",
    "deploy/environments/prod/values-dashboard.yaml",
    "deploy/environments/prod/values-platform.yaml",
    "deploy/monitoring/kube-prometheus-stack-values.yaml"
)
foreach ($relative in $files) {
    $path = Join-Path $root $relative
    $text = [System.IO.File]::ReadAllText($path)
    $new = [regex]::Replace($text, '\d{1,3}(\.\d{1,3}){3}\.sslip\.io', "$Ip.sslip.io")
    if ($new -ne $text) {
        [System.IO.File]::WriteAllText($path, $new, (New-Object System.Text.UTF8Encoding $false))
        Write-Host "  $relative"
    }
}
Write-Host ""
Write-Host "Adresses :"
Write-Host "  Dashboard : https://dashboard.$Ip.sslip.io"
Write-Host "  API       : pas publique (kubectl port-forward -n app svc/alerts-api-alerts-api 8000:8000)"
Write-Host "  Grafana   : https://grafana.$Ip.sslip.io"
Write-Host "  MQTT TLS  : mqtt.$Ip.sslip.io:8883 (bridge du PC1)"
