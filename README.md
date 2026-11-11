# Smart Surveillance — Vidéosurveillance Intelligente de Parking

Monorepo : 3 nœuds fog-edge détectent comportements suspects (vol, violence) via YOLOv8 + ByteTrack, envoient des pistes au fog-hub via MQTT local. Le hub corrèle, score, alerte la sirène et pousse les alertes vérifiées vers l'API cloud (FastAPI + PostgreSQL + MinIO), visible dans un dashboard React. GitOps avec ArgoCD, monitoring Prometheus + Grafana.

## Démarrage rapide (5 commandes)

```bash
git clone https://github.com/smart-surveillance-team/smart-surveillance.git
cd smart-surveillance
cp .env.example .env   # remplir les mots de passe
make up                # démarre Mosquitto + PostgreSQL + MinIO + API
open http://localhost:3000  # dashboard
```

Démarrer un nœud fog-edge (caméra simulée par fichier vidéo) :
```bash
cd fog-edge
python -m venv .venv && .venv/Scripts/activate
pip install -e ".[dev]"
python -m fog_edge.main
```

## Architecture v2

```
  cam-01 → [fog-edge 1] ─┐
  cam-02 → [fog-edge 2] ─┼─ MQTT local ─→ [fog-hub] ──→ MQTT/HTTP ──→ [Cloud]
  cam-03 → [fog-edge 3] ─┘  (Mosquitto       │  règles, score,         API, PostgreSQL,
                              sur le hub)      │  corrélation, clips,    MinIO, dashboard,
                                               │  alarme parking         ArgoCD, Grafana
                                               ↓
                                        sirène / écran local
```

GitOps : `git push main` → GitHub Actions → images GHCR → ArgoCD synchronise cloud + hub + edges.

## Commandes make

| Commande       | Description                              |
|----------------|------------------------------------------|
| `make up`      | Démarre la pile locale (détaché)         |
| `make down`    | Arrête la pile locale                    |
| `make build`   | Construit toutes les images Docker       |
| `make test`    | Lance tous les tests unitaires et contrat|
| `make lint`    | Lance pre-commit sur tous les fichiers   |
| `make kind-up` | Crée le cluster Kind local               |
| `make help`    | Liste toutes les cibles                  |

## Contrats (gelés en semaine 1)

Voir `contracts/` — tout changement requiert une PR approuvée par les 3 membres.

## Équipe

| Rôle | Périmètre |
|------|-----------|
| P1 — Dev / Craftsmanship | `cloud-api/`, `dashboard/`, `fog-hub/`, `contracts/` |
| P2 — Fog / IA | `fog-edge/`, `eval/` |
| P3 — Cloud / DevOps | `deploy/`, `.github/workflows/`, `docker-compose.yml`, `Makefile` |
