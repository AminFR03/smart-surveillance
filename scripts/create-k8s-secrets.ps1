# Crée tous les Secrets Kubernetes du cloud (jamais dans Git) :
#   platform : platform-postgres-secret, platform-minio-secret, mosquitto-cloud-passwords
#   app      : cloud-api-secret
#   monitoring : grafana-admin-secret
#
# Les mots de passe sont générés au hasard la première fois, puis gardés dans
#   $HOME\.smart-surveillance\secrets.env   (hors du dépôt)
# et réutilisés aux lancements suivants : PostgreSQL ne garde que le mot de passe de sa
# toute première initialisation, il ne faut donc pas en changer.
#
# Utilisation (kubectl doit viser le bon cluster, Docker Desktop doit tourner) :
#   .\scripts\create-k8s-secrets.ps1
param(
    [string]$SecretsFile = (Join-Path $HOME ".smart-surveillance\secrets.env"),
    [string]$MqttUser = "pc1-bridge"
)
$ErrorActionPreference = "Stop"

function New-RandomPassword([int]$Length = 24) {
    $chars = [char[]]"abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # pragma: allowlist secret
    $bytes = New-Object byte[] $Length
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    -join ($bytes | ForEach-Object { $chars[$_ % $chars.Length] })
}

# 1. Lire ou créer le fichier de mots de passe local
$values = @{}
if (Test-Path $SecretsFile) {
    Get-Content $SecretsFile | Where-Object { $_ -match "^\s*([A-Z_]+)=(.*)$" } |
        ForEach-Object { $values[$Matches[1]] = $Matches[2] }
}
$defaults = [ordered]@{
    POSTGRES_PASSWORD = { New-RandomPassword }
    MINIO_USER        = { "surveillance" }
    MINIO_PASSWORD    = { New-RandomPassword }
    MQTT_USER         = { $MqttUser }
    MQTT_PASSWORD     = { New-RandomPassword }
    GRAFANA_PASSWORD  = { New-RandomPassword 16 }
}
foreach ($key in $defaults.Keys) {
    if (-not $values[$key]) { $values[$key] = & $defaults[$key] }
}
New-Item -ItemType Directory -Force (Split-Path $SecretsFile) | Out-Null
$defaults.Keys | ForEach-Object { "$_=$($values[$_])" } | Set-Content -Encoding ascii $SecretsFile
Write-Host "Mots de passe dans $SecretsFile (garde ce fichier pour toi)."

function Set-Secret([string]$Namespace, [string]$Name, [string[]]$KubectlArgs) {
    kubectl create namespace $Namespace --dry-run=client -o yaml | kubectl apply -f - | Out-Null
    kubectl create secret generic $Name -n $Namespace @KubectlArgs --dry-run=client -o yaml |
        kubectl apply -f - | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Échec de la création du Secret $Namespace/$Name" }
    Write-Host "  Secret $Namespace/$Name prêt"
}

# 2. PostgreSQL et MinIO
Set-Secret platform platform-postgres-secret @(
    "--from-literal=postgres-password=$($values.POSTGRES_PASSWORD)",
    "--from-literal=user-password=$($values.POSTGRES_PASSWORD)")
Set-Secret platform platform-minio-secret @(
    "--from-literal=root-user=$($values.MINIO_USER)",
    "--from-literal=root-password=$($values.MINIO_PASSWORD)")

# 3. Mosquitto : fichier de mots de passe au format mosquitto_passwd (haché, jamais en clair)
$passwords = docker run --rm eclipse-mosquitto:2.0.20 sh -c `
    "mosquitto_passwd -c -b /tmp/passwords '$($values.MQTT_USER)' '$($values.MQTT_PASSWORD)' >/dev/null && cat /tmp/passwords"
if ($LASTEXITCODE -ne 0 -or -not $passwords) { throw "mosquitto_passwd a échoué (Docker Desktop est-il lancé ?)" }
$tmp = New-TemporaryFile
try {
    [System.IO.File]::WriteAllText($tmp.FullName, (($passwords -join "`n").Trim() + "`n"))
    Set-Secret platform mosquitto-cloud-passwords @("--from-file=passwords=$($tmp.FullName)")
} finally {
    Remove-Item $tmp -Force
}

# 4. API : connexion PostgreSQL et clés MinIO
$databaseUrl = "postgresql+psycopg://surveillance:$($values.POSTGRES_PASSWORD)@postgresql.platform.svc.cluster.local:5432/surveillance"
Set-Secret app cloud-api-secret @(
    "--from-literal=DATABASE_URL=$databaseUrl",
    "--from-literal=MINIO_ACCESS_KEY=$($values.MINIO_USER)",
    "--from-literal=MINIO_SECRET_KEY=$($values.MINIO_PASSWORD)")

# 5. Grafana
Set-Secret monitoring grafana-admin-secret @(
    "--from-literal=admin-user=admin",
    "--from-literal=admin-password=$($values.GRAFANA_PASSWORD)")

Write-Host "Tous les Secrets sont prêts."
