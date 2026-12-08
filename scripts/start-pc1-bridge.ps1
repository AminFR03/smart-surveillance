# PC1 (parking) : relance le Mosquitto local avec un bridge vers le Mosquitto du cloud.
#
# Le fog-hub publie ses alertes sur le broker local (surveillance/<site>/hub/alerts).
# Le bridge les recopie vers le cloud en MQTT over TLS (port 8883) avec mot de passe.
# Si internet coupe, le broker local garde les messages (QoS 1, cleansession false)
# et les envoie au retour : en plus de l'outbox SQLite du hub.
#
# Utilisation (Docker Desktop lancé) :
#   .\scripts\start-pc1-bridge.ps1 -CloudHost mqtt.20.1.2.3.sslip.io
# Le mot de passe vient de $HOME\.smart-surveillance\secrets.env (créé par create-k8s-secrets.ps1).
# Pour revenir au broker local seul : docker rm -f mosquitto (le .bat de démo le recrée).
param(
    [Parameter(Mandatory = $true)]
    [string]$CloudHost,
    [int]$CloudPort = 8883,
    [string]$SecretsFile = (Join-Path $HOME ".smart-surveillance\secrets.env"),
    # Test seulement (certificat auto-signé, ex. Kind) : fichier CA à faire confiance.
    [string]$CaFile,
    # Nom et port du conteneur local (les .bat de démo utilisent "mosquitto" sur 1883).
    [string]$ContainerName = "mosquitto",
    [int]$LocalPort = 1883
)
$ErrorActionPreference = "Stop"

if (-not (Test-Path $SecretsFile)) { throw "Fichier $SecretsFile introuvable : copie-le depuis le PC qui a créé les Secrets." }
$values = @{}
Get-Content $SecretsFile | Where-Object { $_ -match "^\s*([A-Z_]+)=(.*)$" } |
    ForEach-Object { $values[$Matches[1]] = $Matches[2] }

$configDir = Join-Path $HOME ".smart-surveillance\$ContainerName"
New-Item -ItemType Directory -Force $configDir | Out-Null
$tlsLines = if ($CaFile) {
    Copy-Item $CaFile (Join-Path $configDir "ca.crt") -Force
    "bridge_cafile /mosquitto/config/ca.crt"
} else {
    # Certificat Let's Encrypt : les CA publiques de l'image suffisent.
    "bridge_capath /etc/ssl/certs"
}
$config = @"
# Généré par scripts/start-pc1-bridge.ps1 — ne pas commiter (contient le mot de passe).
per_listener_settings true
persistence true
persistence_location /mosquitto/data/
log_dest stdout

# Broker local du parking : comme avant (nœuds edge, hubs, API locale).
listener 1883
allow_anonymous true

# Bridge vers le cloud.
connection cloud
address ${CloudHost}:${CloudPort}
remote_clientid pc1-bridge
remote_username $($values.MQTT_USER)
remote_password $($values.MQTT_PASSWORD)
$tlsLines
bridge_protocol_version mqttv311
cleansession false
start_type automatic
restart_timeout 5 30
notifications false
# Seules les alertes du hub partent vers le cloud (pas les pistes ni les heartbeats).
topic surveillance/+/hub/alerts out 1
"@
[System.IO.File]::WriteAllText((Join-Path $configDir "mosquitto.conf"), $config.Replace("`r`n", "`n"))

if (docker ps -aq --filter "name=^${ContainerName}$") { docker rm -f $ContainerName | Out-Null }
docker run -d --name $ContainerName --restart unless-stopped -p "${LocalPort}:1883" `
    -v "${configDir}:/mosquitto/config" -v "${ContainerName}-data:/mosquitto/data" `
    eclipse-mosquitto:2.0.20 | Out-Null
if ($LASTEXITCODE -ne 0) { throw "Impossible de démarrer Mosquitto (Docker Desktop est-il lancé ?)" }

Start-Sleep -Seconds 4
Write-Host "Mosquitto local + bridge vers ${CloudHost}:${CloudPort} :"
docker logs $ContainerName 2>&1 | Select-String -Pattern "bridge|cloud|Error|error" | Select-Object -Last 5
