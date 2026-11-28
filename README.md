# Smart Surveillance — Vidéosurveillance intelligente de parking (fog / cloud)

Des caméras surveillent un parking. Au lieu d'envoyer la vidéo dans le cloud, des **nœuds fog**
l'analysent sur place (YOLOv8n + ByteTrack, pose YOLOv8n-pose à la demande). Un **fog-hub**
applique des règles (zone interdite, rôdeur, bagarre, personne au sol), donne une gravité et
envoie au **cloud** des alertes légères (JSON + 1 à 3 images clés), affichées dans un dashboard web.
La vidéo ne quitte jamais le site.

Projet d'équipe — ENIS, Génie Informatique — novembre 2026 → janvier 2027.

## Architecture

```
 FOG-EDGE (1 nœud par caméra)          FOG-HUB (local)                     CLOUD
 cam-01 → [edge-1] ┐                  ┌──────────────────────────┐        ┌────────────────────┐
 cam-02 → [edge-2] ┼── MQTT ────────► │ hub actif (priorité 1)   │ MQTT   │ cloud-api FastAPI   │
 cam-03 → [edge-3] ┘  pistes JSON     │ règles, score, fusion,   │ ─────► │ (mémoire ou         │
   ▲ heartbeat 2 s,    + candidats    │ anti-spam, sirène,       │ alerte │  PostgreSQL+MinIO)  │
   │ reprise de caméra                │ outbox SQLite            │  v2    │ dashboard React     │
   │ offloading de la pose            │ hub de secours (prio 2)  │        └────────────────────┘
                                      └──────────────────────────┘
                      broker MQTT : Mosquitto (sur le PC du hub)
```

| Couche | Rôle | Dossier |
|---|---|---|
| Fog-edge | **Voir** : détecter, suivre, analyser les bras (ne décide rien) | `fog-edge/` |
| Fog-hub | **Décider** : règles, score Info / Suspecte / Critique, sirène | `fog-hub/` |
| Cloud | **Garder et montrer** : contrat, anti-doublon, historique, dashboard | `cloud-api/`, `dashboard/` |
| Contrats | Messages MQTT et API (JSON Schema, OpenAPI) | `contracts/` |

**Tolérance aux pannes et répartition de charge**
- **Panne d'un nœud** : les nœuds s'envoient un heartbeat toutes les 2 s ; si l'un se tait 10 s,
  le nœud le moins chargé reprend sa caméra, puis la rend quand il revient.
- **Offloading** : un nœud à plus de 80 % de CPU envoie le calcul de la pose au nœud le moins chargé
  (réponse attendue 1,5 s, sinon calcul sur place).
- **Panne du hub** : un hub de secours (priorité 2) reprend en quelques secondes et rejoue
  les détections de la panne. Le cloud coupé : le hub garde les alertes (outbox) et les renvoie.

## Prérequis

- Windows 10/11, **Python 3.12**, **Git**.
- PC du hub et du cloud : **Docker Desktop** (pour Mosquitto) et **Node.js 20+** (dashboard).
- Vidéos (non versionnées) dans `eval/videos/` : `cam01.mp4`, `cam02.mp4`, `cam03.mp4`
  (EPFL Campus, même lieu sous 3 angles) et `airtlab/cam01.mp4`, `cam02.mp4` (bagarres).
  Sources et citations : [`eval/README.md`](eval/README.md).

## Installation (une fois)

PowerShell, depuis le dossier du projet. Taper les commandes une par une.

```powershell
# 1. Fog-edge (et fog-hub, qui utilise le même environnement)
cd fog-edge
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m pip uninstall -y opencv-python-headless
.\.venv\Scripts\python.exe -m pip install --force-reinstall --no-deps opencv-python
New-Item -ItemType Directory -Force models
.\.venv\Scripts\python.exe -c "from ultralytics import YOLO; import shutil; YOLO('yolov8n.pt'); shutil.move('yolov8n.pt', 'models/yolov8n.pt')"
.\.venv\Scripts\python.exe -c "from ultralytics import YOLO; import shutil; YOLO('yolov8n-pose.pt'); shutil.move('yolov8n-pose.pt', 'models/yolov8n-pose.pt')"
cd ..

# 2. API cloud
cd cloud-api
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
cd ..

# 3. Dashboard
cd dashboard
npm ci
cd ..

# 4. Broker MQTT (Docker Desktop ouvert)
docker run -d --name mosquitto -p 1883:1883 eclipse-mosquitto:2.0.20 mosquitto -c /mosquitto-no-auth.conf
```

## Lancer la démo

Ouvrir **Docker Desktop**, puis double-cliquer un fichier du dossier [`demo/`](demo/) :

| Fichier | Où | Ce qu'il lance |
|---|---|---|
| `demo-pc1-seul.bat` | 1 seul PC | Mosquitto, API, dashboard, fog-hub, moniteur MQTT, 3 caméras ; ouvre http://localhost:5173 |
| `demo-pc1-3pc.bat` | PC1 (2 ou 3 PC) | Pareil avec le nœud `edge-1` ; trouve l'IP du PC et ouvre le dashboard au réseau. Mettre `PC2_IP` et `PC3_IP` en haut du fichier (`PC3_IP` vide : `edge-3` tourne sur le PC1). `SIMULATE_CPU=95` pour montrer l'offloading |
| `demo-pc2-amin.bat` | PC2 | Nœud `edge-2`, hub de secours `hub-2`, et sa caméra dans le navigateur. Mettre `PC1_IP` en haut |
| `demo-pc3-donia.bat` | PC3 | Nœud `edge-3` et sa caméra dans le navigateur. Mettre `PC1_IP` en haut |
| `arreter-demo.bat` | chaque PC | Arrête les programmes de la démo et Mosquitto |

**À plusieurs PC** : même Wi-Fi, profil réseau « Privé », et pare-feu ouvert (cmd administrateur) :
```bat
netsh advfirewall firewall add rule name="Projet MQTT 1883" dir=in action=allow protocol=TCP localport=1883 profile=private
netsh advfirewall firewall add rule name="Projet cameras 8101-8103" dir=in action=allow protocol=TCP localport=8101-8103 profile=private
netsh advfirewall firewall add rule name="Projet dashboard 5173" dir=in action=allow protocol=TCP localport=5173 profile=private
```
Les deux premières sur le PC1 ; la deuxième sur les PC2 / PC3 ; la troisième sur le PC1 pour que
les autres PC voient le dashboard (`http://<IP du PC1>:5173`).

### Lancement à la main (sans les .bat)

```powershell
docker start mosquitto
# API : écoute les alertes du hub
cd cloud-api; $env:MQTT_ENABLED="true"; .\.venv\Scripts\python.exe -m uvicorn alerts_api.main:create_app --factory --port 8000
# Dashboard : http://localhost:5173
cd dashboard; npm run dev
# Fog-hub (--hub-node hub-2 --priority 2 pour un hub de secours)
cd fog-hub; ..\fog-edge\.venv\Scripts\python.exe run_hub.py --zones-dir ..\fog-edge\config\epfl
# Moniteur MQTT lisible (caméras, nœuds, hubs, offloading)
cd fog-edge; .\.venv\Scripts\python.exe simulation\mqtt_monitor.py
# Les 3 caméras sur un PC...
cd fog-edge; .\.venv\Scripts\python.exe simulation\main.py --loop --pose
# ...ou un nœud par PC (heartbeat, reprise, offloading)
cd fog-edge; .\.venv\Scripts\python.exe simulation\node.py --node edge-1 --backup cam-02 cam-03 --loop --pose
```

### Ce qu'on peut montrer
1. **Alertes réelles** : une personne reste 2 s dans la zone interdite → alerte *Intrusion* (Suspecte)
   avec l'image de la caméra. Bagarre vue par 1 caméra = Suspecte, par 2 caméras = Critique + sirène
   (vidéos airtlab : `simulation\main.py --pose --cameras cam-01 cam-02 --videos-dir ..\eval\videos\airtlab`).
2. **Panne d'un nœud** : fermer la fenêtre d'un nœud → ~10 s après, un autre nœud reprend sa caméra.
3. **Offloading** : `SIMULATE_CPU=95` sur le PC1 → le moniteur affiche « edge-1 → edge-2 ».
4. **Panne du hub** : fermer la fenêtre du fog-hub du PC1 → le hub de secours devient actif.

## Tests et qualité

```powershell
cd fog-edge;  .\.venv\Scripts\python.exe -m pytest tests/unit tests/contract --cov=src
cd fog-hub;   ..\fog-edge\.venv\Scripts\python.exe -m pytest tests/unit tests/contract --cov=src
cd cloud-api; .\.venv\Scripts\python.exe -m pytest tests/unit tests/contract
cd dashboard; npx vitest run
```
Architecture hexagonale (le `domain/` n'importe aucune bibliothèque externe), contrats versionnés
dans [`contracts/`](contracts/), hooks pre-commit (ruff, black, mypy, detect-secrets),
CI GitHub par module (lint, typage, tests, couverture ≥ 80 %).

## Résultats mesurés

| Mesure | Résultat |
|---|---|
| Seuil de bagarre (vitesse des poignets), choisi par mesure | discussion ≤ 3,4 ; bagarres 4,1 à 9,0 → seuil **4,0** |
| Scène calme EPFL (69 s, avec la pose) | **0 alerte violence**, ~5 intrusions Suspectes |
| Bagarre airtlab | 1 caméra : Suspecte (50) ; 2 caméras : **Critique (65)** + sirène |
| Panne d'un nœud | caméra reprise en **6 à 10 s** |
| Offloading (charge simulée sur 1 PC) | **> 50 poses** calculées par un autre nœud en 15 s |
| Panne du hub | hub de secours actif en **3 s**, alertes suivantes envoyées par lui |

## Limites connues

- CPU seul : 3 à 5 images par seconde et par caméra.
- La pose ne mesure que la vitesse des poignets (une danse peut donner une alerte Suspecte).
- Le broker Mosquitto du PC1 reste un point unique de panne.
- La règle « vol de véhicule » et les clips vidéo ne sont pas encore branchés ; l'évaluation
  chiffrée sur nos propres vidéos de parking reste à faire (voir le plan).

## Documentation

- [`docs/PLAN-IMPLEMENTATION-FINAL.pdf`](docs/PLAN-IMPLEMENTATION-FINAL.pdf) — état du projet et travail restant
- [`docs/architecture.md`](docs/architecture.md), [`docs/rules.md`](docs/rules.md), [`docs/adr/`](docs/adr/) — choix d'architecture
- [`contracts/mqtt-topics.md`](contracts/mqtt-topics.md) — tous les messages MQTT
- README de chaque module : [`fog-edge`](fog-edge/README.md), [`fog-hub`](fog-hub/README.md),
  [`cloud-api`](cloud-api/README.md), [`dashboard`](dashboard/README.md), [`eval`](eval/README.md)

## Équipe

| Rôle | Périmètre |
|---|---|
| P1 — Développement et qualité | `fog-hub/`, `cloud-api/`, `dashboard/`, `contracts/` |
| P2 — Fog / IA | `fog-edge/`, `eval/` |
| P3 — Cloud / DevOps | `deploy/`, `.github/workflows/`, `docker-compose.yml`, `Makefile` |
