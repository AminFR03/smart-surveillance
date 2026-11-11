# alerts-api

API cloud (FastAPI, architecture hexagonale) : reçoit les alertes du fog par MQTT ou HTTP,
stocke les photos dans MinIO et les métadonnées dans PostgreSQL, et les expose au dashboard.
Voir [`docs/architecture.md`](../docs/architecture.md).

## Lancer en local

```bash
py -3.12 -m venv .venv
.venv\Scripts\activate            # Windows (Linux/macOS : source .venv/bin/activate)
pip install -e ".[dev]"
```

Sans aucun service externe (stockage en mémoire, pratique pour le dashboard) :

```bash
uvicorn alerts_api.main:create_app --factory --reload
```

Avec PostgreSQL, MinIO et Mosquitto (pile `docker compose` de P3) :

```bash
set STORAGE_BACKEND=external
set MQTT_ENABLED=true
alembic upgrade head
uvicorn alerts_api.main:create_app --factory --reload
```

Documentation interactive : <http://localhost:8000/docs>.

## Tests

```bash
pytest -m "not integration"                       # unitaires + contrat, sans Docker
pytest -m integration                             # PostgreSQL, MinIO, Mosquitto via testcontainers
pytest --cov=alerts_api.domain --cov=alerts_api.application --cov-fail-under=80
ruff check . && black --check . && mypy src
```

Après un changement de route ou de schéma, régénérer le contrat REST (PR approuvée par les trois) :

```bash
python scripts/export_openapi.py
```

## Configuration (variables d'environnement)

| Variable | Défaut | Rôle |
|---|---|---|
| `STORAGE_BACKEND` | `memory` | `memory` ou `external` (PostgreSQL + MinIO) |
| `DATABASE_URL` | `postgresql+psycopg://alerts:alerts@localhost:5432/alerts` | Connexion PostgreSQL (valeur de dev) | <!-- pragma: allowlist secret -->
| `MINIO_ENDPOINT` | `localhost:9000` | Adresse MinIO vue par l'API |
| `MINIO_PUBLIC_ENDPOINT` | — | Adresse MinIO vue par le navigateur (liens signés des photos) |
| `MINIO_ACCESS_KEY` / `MINIO_SECRET_KEY` | `minioadmin` | Identifiants MinIO (Secret Kubernetes en prod) |
| `MINIO_BUCKET` | `alert-photos` | Bucket des photos (créé au démarrage) |
| `MINIO_SECURE` | `false` | HTTPS vers MinIO |
| `PHOTO_URL_TTL_SECONDS` | `300` | Durée de validité des liens de photo |
| `MQTT_ENABLED` | `false` | Démarrer l'abonné MQTT |
| `MQTT_HOST` / `MQTT_PORT` | `localhost` / `1883` | Courtier Mosquitto |
| `MQTT_USERNAME` / `MQTT_PASSWORD` | — | Identifiants du courtier, si activés |
| `MQTT_TOPIC` | `$share/alerts-api/surveillance/+/hub/alerts` | Abonnement (partagé entre réplicas) |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | Origines autorisées (dashboard en dev) |
| `LOG_LEVEL` | `INFO` | Niveau de journalisation |

## Sondes Kubernetes

- liveness : `GET /health`
- readiness : `GET /health/ready` (503 si PostgreSQL ou MinIO ne répond pas)
- métriques : `GET /metrics` sur le port 8000
