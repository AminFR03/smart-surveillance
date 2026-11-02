# Architecture

## Vue d'ensemble

```
 Caméras ──flux──▶ Nœud fog (K3s)                       Cloud (Kubernetes)
                   fog-detector  ──MQTT QoS 1──▶ Mosquitto ──▶ alerts-api ──▶ PostgreSQL (alertes)
                   │  YOLOv8n + OpenCV                         │      └────▶ MinIO (photos)
                   │  outbox SQLite (hors ligne)               ▼
                   └▶ alarme locale                         dashboard (React + nginx)
```

Le fog analyse la vidéo sur place et n'envoie que des **événements d'alerte** (photo réduite,
heure, lieu). Le cloud les reçoit, les stocke et les affiche. Les seules interfaces partagées
entre les trois pistes sont les contrats de [`contracts/`](../contracts).

## alerts-api : architecture hexagonale

```
                 adaptateurs entrants                       adaptateurs sortants
            ┌──────────────────────────┐              ┌────────────────────────────┐
  MQTT ───▶ │ mqtt/subscriber.py       │              │ postgres_repository.py     │──▶ PostgreSQL
            │                          │   ┌──────┐   │                            │
  HTTP ───▶ │ http/routes.py           │──▶│ app. │──▶│ minio_storage.py           │──▶ MinIO
            │ http/health.py (/metrics)│   └──┬───┘   │                            │
            └──────────────────────────┘      │       │ in_memory.py (tests, dev)  │
                                         ┌────▼───┐   └────────────────────────────┘
                                         │ domain │  ◀── ports.py : AlertRepository, PhotoStorage, Clock
                                         └────────┘
```

| Couche | Dossier | Rôle | Dépend de |
|---|---|---|---|
| Domaine | `src/alerts_api/domain/` | `Alert`, `BoundingBox`, règles de validation, ports (interfaces) | rien (Python pur) |
| Application | `src/alerts_api/application/` | Cas d'usage `IngestAlert`, `ListAlerts`, `GetAlert`, `GetAlertPhoto` | domaine |
| Adaptateurs entrants | `src/alerts_api/adapters/inbound/` | Traduisent MQTT et HTTP en appels aux cas d'usage | application |
| Adaptateurs sortants | `src/alerts_api/adapters/outbound/` | Implémentent les ports avec PostgreSQL, MinIO, la mémoire | domaine |
| Assemblage | `src/alerts_api/main.py`, `container.py` | Choisit les adaptateurs selon la configuration | tout |

**Règle de dépendance :** les flèches pointent toujours vers le domaine. Le domaine ne connaît
ni FastAPI, ni SQLAlchemy, ni paho, ni MinIO ; c'est vérifié en relecture et par la
couverture (les tests du domaine et de l'application tournent sans aucun service externe).

**Pourquoi c'est utile ici :**

- Les cas d'usage sont testés en TDD avec `in_memory.py`, en quelques millisecondes.
- L'API démarre sans PostgreSQL ni MinIO (`STORAGE_BACKEND=memory`) pour développer le dashboard.
- MQTT et `POST /alerts` partagent exactement le même chemin (`alert_event.py` → `IngestAlert`).
- Passer de MinIO à S3 ne touche qu'un adaptateur.

## Parcours d'une alerte

1. Le fog publie l'événement sur `surveillance/{site}/{camera_id}/alerts` (QoS 1).
2. `MqttAlertSubscriber` le reçoit ; `AlertMessageHandler` valide le JSON contre le contrat
   (`AlertEventIn`) et vérifie que le topic correspond au corps.
3. `IngestAlert` :
   1. ignore l'événement si son `event_id` est déjà connu (doublon QoS 1 ou rejeu de l'outbox) ;
   2. construit l'`Alert` (règles du domaine) et vérifie la photo (JPEG, ≤ 150 Ko) ;
   3. enregistre la photo dans MinIO sous `{site}/{camera_id}/{event_id}.jpg` ;
   4. insère la ligne dans PostgreSQL (`ON CONFLICT DO NOTHING` protège des courses entre réplicas).
4. Le message est acquitté au courtier. En cas de panne de PostgreSQL ou de MinIO, il **n'est pas
   acquitté** : le courtier le relivrera à la reconnexion (session persistante).
5. Le dashboard interroge `GET /alerts` toutes les 5 s ; la photo est servie par une redirection
   307 vers un lien MinIO signé de courte durée.

## Fiabilité

| Situation | Comportement |
|---|---|
| Même message livré deux fois | `event_id` déjà connu → ignoré, `alerts_duplicate_total` +1 |
| Message invalide | Journalisé, acquitté, ignoré ; `alerts_rejected_total` +1 ; l'abonné continue |
| PostgreSQL ou MinIO en panne | Message non acquitté ; `/health/ready` renvoie 503 et Kubernetes retire le pod |
| Fog hors ligne puis reconnecté | Les alertes rejouées gardent leur `detected_at` d'origine ; le dashboard affiche le délai |
| Plusieurs réplicas de l'API | Abonnement partagé `$share/alerts-api/...` ; contrainte d'unicité sur `event_id` |

## Observabilité

`GET /metrics` (Prometheus) : `alerts_received_total`, `alerts_duplicate_total`,
`alerts_rejected_total` et l'histogramme `ingest_seconds`, tous étiquetés par `source`
(`mqtt` ou `http`).

## Décisions

Voir [`docs/adr/`](adr/).
