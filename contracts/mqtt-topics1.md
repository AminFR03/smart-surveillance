# Spécification des Topics MQTT

## Vue d'ensemble

Le système de vidéosurveillance repose sur un courtier Mosquitto local déployé sur le nœud **fog-hub**.
Toutes les communications edge ↔ hub restent fonctionnelles même en cas de coupure de la connexion Internet vers le cloud.

## Hiérarchie des Topics

| Topic | Sens | QoS | Retained | Fréquence / Déclencheur | Format Payload |
|---|---|---|---|---|---|
| `surveillance/{site}/{camera_id}/tracks` | Edge ➔ Hub | 0 | Non | ~5 msgs/sec | `contracts/track-event.schema.json` |
| `surveillance/{site}/{camera_id}/candidates` | Edge ➔ Hub | 1 | Non | Sur événement suspect | `contracts/candidate-event.schema.json` |
| `surveillance/{site}/{camera_id}/clip-request` | Hub ➔ Edge | 1 | Non | Sur alerte confirmée | JSON `{"request_id": "...", "event_id": "...", "from": "...", "to": "..."}` |
| `surveillance/{site}/{node}/status` | Tous ➔ Hub/Cloud | 0 | **Oui** | Démarrage + Last Will | JSON `{"state": "online\|offline", ...}` |
| `surveillance/{site}/hub/alerts` | Hub ➔ Cloud | 1 | Non | Sur alerte qualifiée | `contracts/alert-event.schema.json` |

## Détails des Topics Edge

### 1. Pistes en continu (`tracks`)
- **Topic** : `surveillance/{site}/{camera_id}/tracks`
- **Exemple** : `surveillance/parking-nord/cam-01/tracks`
- **Objectif** : Transmettre en quasi temps réel (~5 FPS) les boîtes englobantes et identifiants persistants calculés par ByteTrack.
- **Politique réseau** : QoS 0 afin d'éviter toute surcharge réseau ou mise en mémoire tampon inutile en cas de latence.

### 2. Candidats suspects (`candidates`)
- **Topic** : `surveillance/{site}/{camera_id}/candidates`
- **Exemple** : `surveillance/parking-nord/cam-01/candidates`
- **Objectif** : Transmettre les indices pré-filtrés issus de la pose ou de la proximité (ex: contact prolongé, vitesse anormale des bras, personne au sol).
- **Politique réseau** : QoS 1 + tampon SQLite local (`outbox.db`) en cas de déconnexion temporaire du hub.

### 3. Statut et Last Will Testament (`status`)
- **Topic** : `surveillance/{site}/{fog_node}/status`
- **Exemple** : `surveillance/parking-nord/edge-1/status`
- **Payload Online** : `{"state": "online", "camera_id": "cam-01", "fps": 5.0, "timestamp": "2026-11-20T22:14:00Z"}`
- **Last Will** : `{"state": "offline", "camera_id": "cam-01", "timestamp": "2026-11-20T22:14:00Z"}` (retained)

### 4. Requête d'extraction de clip (`clip-request`)
- **Topic** : `surveillance/{site}/{camera_id}/clip-request`
- **Payload** :
```json
{
  "request_id": "8f381c62-...",
  "event_id": "c13d8e90-...",
  "from": "2026-11-20T22:14:00.000Z",
  "to": "2026-11-20T22:14:20.000Z"
}
```

