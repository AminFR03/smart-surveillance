# Smart Surveillance — Intelligent Video Surveillance

A monorepo: fog node detects intrusions with YOLOv8, sends alerts via MQTT to a cloud API (FastAPI + PostgreSQL + MinIO), displayed in a React dashboard. GitOps with ArgoCD, monitoring with Prometheus + Grafana.

## Quick start (5 commands)

```bash
git clone https://github.com/smart-surveillance-team/smart-surveillance.git
cd smart-surveillance
cp .env.example .env   # fill in the passwords
make up                # starts Mosquitto + PostgreSQL + MinIO (+ API + dashboard when available)
open http://localhost:3000  # dashboard
```

To also start the fog detector (run on a separate machine or locally):
```bash
cd fog-detector && python -m fog_detector.main
```

## Architecture

```
[Fog node] --MQTT QoS1--> [Mosquitto] --> [cloud-api (FastAPI)]
                                              |          |
                                         [PostgreSQL]  [MinIO]
                                              |
                                         [dashboard (React)]
```

GitOps: `git push main` → GitHub Actions builds & pushes images to GHCR → ArgoCD syncs cloud + fog.

## Useful make targets

| Command        | Description                         |
|----------------|-------------------------------------|
| `make up`      | Start local stack (detached)        |
| `make down`    | Stop local stack                    |
| `make build`   | Build images                        |
| `make test`    | Run all tests                       |
| `make lint`    | Run pre-commit on all files         |
| `make kind-up` | Create local Kind cluster           |
| `make help`    | List all targets                    |

## Contracts (frozen since week 1)

See `contracts/` — any change requires a PR approved by all 3 team members.

## Team

| Role | Scope |
|------|-------|
| P1 — Dev/Craftsmanship | `cloud-api/`, `dashboard/`, `contracts/` |
| P2 — Fog/IA | `fog-detector/` |
| P3 — Cloud/DevOps | `deploy/`, `.github/workflows/`, `docker-compose.yml`, `Makefile` |
