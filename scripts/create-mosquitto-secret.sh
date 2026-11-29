#!/usr/bin/env bash
# Crée le Secret Kubernetes pour les mots de passe Mosquitto (côté cloud).
# Usage : MQTT_USER=... MQTT_PASS=... bash scripts/create-mosquitto-secret.sh
set -euo pipefail

MQTT_USER="${MQTT_USER:-<CHANGE_ME_MQTT_USER>}"
MQTT_PASS="${MQTT_PASS:-<CHANGE_ME_MQTT_PASS>}" # pragma: allowlist secret

# Génère le fichier passwords au format Mosquitto
docker run --rm eclipse-mosquitto:2 \
    mosquitto_passwd -c -b /dev/stdout "${MQTT_USER}" "${MQTT_PASS}" > /tmp/mosquitto-passwords

kubectl create secret generic mosquitto-cloud-passwords \
    -n platform \
    --from-file=passwords=/tmp/mosquitto-passwords \
    --dry-run=client -o yaml | kubectl apply -f -

rm -f /tmp/mosquitto-passwords
echo "Secret mosquitto-cloud-passwords créé dans le namespace platform."
