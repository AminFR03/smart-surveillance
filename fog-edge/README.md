# Fog-Edge – Nœud Caméra / Vision & IA

Composant logiciel embarqué pour la vidéosurveillance intelligente de parking (détection de comportements de vol et de violence).
Responsabilité : **Personne 2 (Fog edge / IA)**.

---

## 1. Rôle du Nœud Fog-Edge

Chaque caméra est connectée à une instance locale de `fog-edge`. Le nœud accomplit les fonctions suivantes :
- **Acquisition vidéo** : fichiers vidéo, flux RTSP ou webcams USB à cadence régulée (`FPS_LIMIT=5`).
- **Détection & Suivi d'objets** : YOLOv8n + ByteTrack pour suivre les personnes et véhicules avec des identifiants stables (`track_id`).
- **Estimation de pose conditionnelle** : YOLOv8n-pose (17 points clés COCO) exécuté **uniquement sur déclenchement** (proximité humaine < 1.0 ou proximité d'un véhicule en mouvement).
- **Extraction de caractéristiques brutes** : Vitesse des poignets (coups), orientation corporelle (chute au sol), durée d'interaction.
- **Tampon circulaire de preuve** : Maintien en mémoire vive des 10 dernières secondes en JPEG compressé pour extraction de clips MP4 H.264 sur requête (`clip-request`).
- **Résilience hors ligne** : Alarme locale immédiate (< 2s) et tamponnage persistant des événements candidats dans SQLite (`outbox.db`) en cas de coupure du broker MQTT.

---

## 2. Démarrage Rapide

### Prérequis
- Python 3.12+
- `ffmpeg` installé sur la machine hôte

### Installation
```bash
cd fog-edge
python -m venv .venv
source .venv/bin/activate  # ou .venv\Scripts\activate sous Windows
pip install -e ".[dev]"
```

### Téléchargement des modèles YOLO
```bash
./scripts/download_models.sh
```

### Lancement des Tests
```bash
pytest tests/ -v --cov=fog_edge
```

### Exécution Locale
```bash
# Copier et ajuster les variables d'environnement
cp .env.example .env

# Lancement du nœud edge
python -m fog_edge.main
```

### Simulation : 3 caméras virtuelles

Trois vidéos rejouées comme trois caméras de parking, pour tester edge → hub sans matériel.
Chaque caméra virtuelle utilise **le même pipeline** que le nœud réel (`fog_edge.main.run_camera`) :
YOLOv8n + ByteTrack, puis publication des pistes sur `surveillance/{site}/{camera_id}/tracks`
([contrat](../contracts/track-event.schema.json)). Aucune règle de comportement ici : c'est le rôle du fog-hub.

| Script | Caméra | Vidéo | Métriques |
|---|---|---|---|
| `simulation/camera_01.py` | `cam-01` (nœud `edge-1`) | `eval/videos/cam01.mp4` | `:9101` |
| `simulation/camera_02.py` | `cam-02` (nœud `edge-2`) | `eval/videos/cam02.mp4` | `:9102` |
| `simulation/camera_03.py` | `cam-03` (nœud `edge-3`) | `eval/videos/cam03.mp4` | `:9103` |

```bash
# 1. Mettre les 3 vidéos dans eval/videos/ (elles ne sont pas commitées)
# 2. Pour voir les fenêtres, remplacer OpenCV "headless" par la version avec interface :
pip uninstall -y opencv-python-headless && pip install opencv-python
# 3. Un broker MQTT (celui du fog-hub, ou en local) :
docker run -d -p 1883:1883 eclipse-mosquitto:2.0.20 mosquitto -c /mosquitto-no-auth.conf
# 4. Les 3 caméras ensemble, chacune dans son processus :
python simulation/main.py               # options : --no-display, --loop, --fps 5, --mqtt-host ...
# ou une seule caméra :
python simulation/camera_02.py
```

- **Démarrage synchronisé** : chaque caméra charge YOLO et ouvre sa vidéo, puis attend les autres
  (barrière). Les 3 vidéos partent au même instant et suivent l'horloge réelle : si l'analyse est
  trop lente, des images sont sautées, comme sur une vraie caméra.
- **Arrêt propre** : `Ctrl+C` dans le lanceur arrête les 3 caméras ; `q` ou `Échap` ferme une fenêtre.
- **Erreurs** : vidéo introuvable ou illisible, ou modèle absent → la caméra s'arrête tout de suite
  avec un message clair et ne bloque pas les autres. Broker injoignable → la caméra continue de
  détecter et se reconnecte seule. Fin de vidéo → arrêt normal (ou relecture avec `--loop`).
- Message publié par image (contrat `track-event`) : `camera_id`, `frame_ts` (horodatage UTC) et
  `tracks[]` avec `track_id`, `label` (classe), `bbox` `[x1, y1, x2, y2]` et `confidence`.

### Nœuds : heartbeat, reprise de caméra, offloading

`simulation/node.py` lance **un nœud** (un PC) : ses caméras, plus un heartbeat toutes les 2 s
(`surveillance/{site}/{node}/heartbeat`). Si un nœud se tait 10 s, le nœud de secours le moins
chargé reprend sa caméra ; il la rend au retour. Si le CPU du nœud dépasse 80 %, la pose part vers
le nœud le moins chargé (`pose-request` / `pose-reply`, 1,5 s maximum, sinon calcul sur place).

```powershell
.\.venv\Scripts\python.exe simulation\node.py --node edge-2 --backup cam-01 cam-03 --loop --pose --mqtt-host <IP du hub> --stream-host 0.0.0.0
```
Options : `--offload-threshold 80`, `--no-offload`, `--simulate-cpu 95` (démo), `--torch-threads 2`.
Le code : `domain/cluster.py` (reprise), `domain/offload.py` et `adapters/pose_offload.py` (offloading).

---

## 3. Configuration (Variables d'Environnement)

| Variable | Défaut | Description |
|---|---|---|
| `SITE` | `parking-nord` | Identifiant du site surveillé |
| `CAMERA_ID` | `cam-01` | Identifiant unique de la caméra |
| `FOG_NODE` | `edge-1` | Nom du nœud d'exécution edge |
| `SOURCE` | `file:samples/person.mp4` | Source vidéo (`file:path`, `webcam:0`, `rtsp://...`) |
| `FPS_LIMIT` | `5` | Fréquence de traitement en images par seconde |
| `INPUT_SIZE` | `640` | Résolution d'entrée YOLO (640 ou 320) |
| `CONFIDENCE` | `0.4` | Seuil de confiance de détection |
| `TRACKER` | `config/bytetrack.yaml` | Fichier de configuration ByteTrack |
| `ZONES_FILE` | `config/cam-01.zones.yaml` | Fichier YAML des zones du parking |
| `MQTT_HOST` | `127.0.0.1` | Hôte du broker Mosquitto (sur fog-hub) |
| `MQTT_PORT` | `1883` | Port du broker MQTT |
| `POSE_ENABLED`| `true` | Activation de l'estimation de pose |
| `POSE_WINDOW_S`| `3.0` | Durée de la fenêtre de pose sur déclenchement |
| `BUFFER_SECONDS`| `10.0` | Durée de rétention du tampon circulaire vidéo |
| `OUTBOX_PATH` | `/data/outbox.db` | Chemin de la base SQLite tampon hors ligne |
| `ALARM_MODE` | `console` | Type d'alarme locale (`console`, `gpio`, `screen`) |
| `METRICS_PORT`| `9100` | Port d'exposition Prometheus |

---

## 4. Métriques Exposées (`:9100/metrics`)

- `frames_processed_total` (Counter) : Nombre total d'images traitées.
- `fps` (Gauge) : Cadence effective de traitement.
- `inference_ms` (Histogram) : Latence d'inférence en millisecondes.
- `active_tracks` (Gauge) : Nombre d'objets suivis simultanément.
- `pose_active_seconds_total` (Counter) : Temps cumulé d'exécution de la pose.
- `candidates_published_total{type="..."}` (Counter) : Nombre de candidats émis par catégorie.
- `outbox_size` (Gauge) : Nombre de messages en attente dans l'outbox SQLite.
- `mqtt_connected` (Gauge) : État de la connexion au broker (1 ou 0).
- `source_up` (Gauge) : État de capture du flux vidéo (1 ou 0).

---

## 5. Conteneurisation Docker & K3s

Construction de l'image multi-architecture (amd64 / arm64 pour Raspberry Pi) :
```bash
docker buildx build --platform linux/amd64,linux/arm64 \
  -t ghcr.io/smart-surveillance/fog-edge:0.1.0 .
```
