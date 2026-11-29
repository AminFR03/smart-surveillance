# Crée le Secret Kubernetes pour les mots de passe Mosquitto (côté cloud).
# Usage : $env:MQTT_USER="..."; $env:MQTT_PASS="..."; .\scripts\create-mosquitto-secret.ps1
param(
    [string]$MqttUser = "<CHANGE_ME_MQTT_USER>",
    [string]$MqttPass = "<CHANGE_ME_MQTT_PASS>" # pragma: allowlist secret
)

$tmpFile = "$env:TEMP\mosquitto-passwords"
docker run --rm eclipse-mosquitto:2 `
    mosquitto_passwd -c -b /dev/stdout $MqttUser $MqttPass | Out-File -FilePath $tmpFile -Encoding ascii

kubectl create secret generic mosquitto-cloud-passwords `
    -n platform `
    --from-file=passwords=$tmpFile `
    --dry-run=client -o yaml | kubectl apply -f -

Remove-Item $tmpFile -Force
Write-Host "Secret mosquitto-cloud-passwords créé dans le namespace platform."
