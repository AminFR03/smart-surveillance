# Personne 2 – Fog edge / IA : plan d'implémentation détaillé

Projet : vidéosurveillance de parking (vol + violence) · 3 nœuds **fog-edge** (caméras) + 1 **fog-hub** + cloud · 10 semaines.

Mes dossiers : `fog-edge/` et `eval/`. Je ne touche pas au reste sans PR relue.
Je suis relu par **P1** et je relis **P3** (Dockerfiles et Helm du fog), sous 24 h.

---

## 1. Ma mission en une phrase

Transformer le flux de chaque caméra en **pistes** (personnes et véhicules suivis dans le temps) et en **événements candidats** (deux personnes très proches qui s'agitent, personne qui tombe...), les envoyer au hub, garder 10 s de vidéo en tampon pour la preuve, et continuer à fonctionner si le hub ou internet tombent. Je mesure aussi la qualité de toute la chaîne avec un jeu de vidéos annotées (`eval/`).

**Ce que je ne fais pas** : les règles de vol et de violence finales, le score de gravité, la corrélation entre caméras et l'alerte vers le cloud. C'est le hub (P1). Mon travail : lui fournir des données fiables et bien formatées.

### Règle d'or
L'edge ne dépend jamais du hub ni du cloud pour **détecter** et garder ses preuves. Si MQTT est coupé, l'edge continue, bufferise et reconnecte.

---

## 2. Interfaces avec les autres

| J'attends de | Quoi | Pour quand |
|---|---|---|
| P1 | `track-event.schema.json`, schéma des candidats, `zones.schema.json`, `mqtt-topics.md` fusionnés | Fin S1 |
| P1 | Règles du hub qui consomment mes pistes et candidats | S3–S6 |
| P3 | Mosquitto du hub (Compose puis K3s) accessible depuis l'edge | S1 (Compose) |
| P3 | Nœud K3s avec label `role=fog-edge` pour tests réels | S7 |
| P3 | Chart Helm `fog-edge` (je lui donne les variables) | S6–S7 |

| Je fournis à | Quoi | Pour quand |
|---|---|---|
| P1 | Exemples réels de messages `tracks` et `candidates` (fichiers JSON dans `eval/samples/`) | S3 |
| P1 | Vidéos annotées pour les tests de bout en bout | S3 puis en continu |
| P3 | Dockerfile multi-arch, liste des variables d'environnement, besoins CPU/RAM, métriques exposées | S2, S6 |
| Tous | Benchmark et décision sur l'emplacement de la pose | Fin S1 |

> **Point à ouvrir en semaine 1 (PR dans `contracts/`)** : le plan v2 prévoit les messages `candidates` mais pas de fichier de schéma pour eux. Proposer `contracts/candidate-event.schema.json` (voir §5.3).

---

## 3. Arborescence que je construis

```
fog-edge/
├── pyproject.toml
├── Dockerfile                       # multi-arch amd64 + arm64
├── models/                          # yolov8n.pt, yolov8n-pose.pt (non versionnés)
├── config/
│   ├── cam-01.zones.yaml            # polygones (contrat zones.schema.json)
│   └── cam-01.env.example
├── scripts/
│   ├── download_models.sh
│   ├── benchmark_fps.py
│   └── replay_video.py              # rejoue un fichier comme caméra
├── src/fog_edge/
│   ├── domain/
│   │   ├── detection.py             # Detection, Track, BBox
│   │   ├── zones.py                 # Zone, point_in_polygon, bbox_in_zone
│   │   ├── proximity.py             # distance normalisée entre pistes
│   │   ├── pose_features.py         # vitesse des poignets, personne au sol
│   │   ├── trigger.py               # quand lancer la pose
│   │   ├── candidate_event.py       # CandidateEvent + validation
│   │   ├── ring_buffer.py           # tampon circulaire d'images
│   │   └── ports.py                 # VideoSource, Tracker, PoseEstimator,
│   │                                #   TrackPublisher, CandidatePublisher,
│   │                                #   ClipExporter, LocalAlarm
│   ├── application/
│   │   ├── process_frame.py
│   │   ├── run_pose_on_trigger.py
│   │   ├── export_clip.py
│   │   └── publish_buffered.py      # rejeu des messages en attente
│   ├── adapters/
│   │   ├── opencv_source.py         # fichier | webcam | RTSP
│   │   ├── yolo_tracker.py          # YOLOv8n + ByteTrack
│   │   ├── yolo_pose.py             # YOLOv8n-pose
│   │   ├── mqtt_publisher.py        # paho, reconnexion, last will
│   │   ├── sqlite_buffer.py         # tampon hors ligne
│   │   ├── ffmpeg_clip_exporter.py  # MP4 depuis le ring buffer
│   │   ├── local_alarm.py           # console / buzzer GPIO / écran
│   │   └── fakes.py                 # faux adaptateurs pour les tests
│   ├── metrics.py
│   ├── config.py
│   └── main.py
└── tests/
    ├── unit/
    ├── integration/                 # Mosquitto via testcontainers
    └── contract/                    # messages validés contre les schémas

eval/
├── videos/                          # 8+ scénarios courts (Git LFS ou dossier partagé)
├── annotations/                     # un CSV par vidéo
├── samples/                         # messages JSON de référence
├── run_eval.py
└── README.md
```

---

## 4. Architecture hexagonale de l'edge

Le domaine est du Python pur : aucun import de `cv2`, `ultralytics`, `paho` ou `sqlite3`. Les adaptateurs implémentent les ports.

### 4.1 Objets du domaine

```python
# domain/detection.py
from dataclasses import dataclass
from typing import Literal

Label = Literal["person", "car", "truck", "motorcycle", "bus"]

@dataclass(frozen=True)
class BBox:
    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float: return self.x2 - self.x1
    @property
    def height(self) -> float: return self.y2 - self.y1
    @property
    def center(self) -> tuple[float, float]:
        return ((self.x1 + self.x2) / 2, (self.y1 + self.y2) / 2)

@dataclass(frozen=True)
class Track:
    track_id: int
    label: Label
    bbox: BBox
    confidence: float
```

### 4.2 Ports

```python
# domain/ports.py
from typing import Protocol, Iterator, Sequence
from .detection import Track

class VideoSource(Protocol):
    def frames(self) -> Iterator["Frame"]: ...   # Frame = image + timestamp UTC

class Tracker(Protocol):
    def update(self, frame: "Frame") -> Sequence[Track]: ...

class PoseEstimator(Protocol):
    def estimate(self, frame: "Frame", tracks: Sequence[Track]) -> dict[int, "Pose"]: ...
    # clé = track_id, Pose = 17 points COCO (x, y, confiance)

class TrackPublisher(Protocol):
    def publish_tracks(self, camera_id: str, frame_ts, tracks: Sequence[Track]) -> None: ...

class CandidatePublisher(Protocol):
    def publish_candidate(self, event: "CandidateEvent") -> None: ...

class ClipExporter(Protocol):
    def export(self, frames: Sequence["Frame"], out_path: str) -> str: ...

class LocalAlarm(Protocol):
    def trigger(self, reason: str) -> None: ...
```

### 4.3 Flux d'une image

```
VideoSource ─▶ process_frame
                 ├─ Tracker.update(frame)              → pistes
                 ├─ RingBuffer.push(frame)             → preuve
                 ├─ TrackPublisher (QoS 0)             → hub
                 └─ trigger.should_run_pose(pistes)?
                        └─ oui → run_pose_on_trigger
                                   ├─ PoseEstimator.estimate
                                   ├─ pose_features.* (calcul)
                                   └─ CandidatePublisher (QoS 1) → hub
Hub ─ clip-request ─▶ export_clip ─▶ ClipExporter ─▶ fichier envoyé au hub
```

---

## 5. Contrats que je produis

### 5.1 Pistes (QoS 0, ~5 msg/s)

Topic : `surveillance/{site}/{camera_id}/tracks`

```json
{
  "schema_version": 1,
  "camera_id": "cam-01",
  "frame_ts": "2026-11-20T22:14:03.200Z",
  "tracks": [
    {"track_id": 12, "label": "person", "bbox": [120, 80, 340, 460], "confidence": 0.87}
  ]
}
```

### 5.2 Statut (retained, last will)

Topic : `surveillance/{site}/{fog_node}/status` ; payload `{"state":"online","camera_id":"cam-01","fps":5.1}` ; last will `{"state":"offline"}`.

### 5.3 Candidats (QoS 1), proposition de schéma

Topic : `surveillance/{site}/{camera_id}/candidates`

```json
{
  "schema_version": 1,
  "candidate_id": "uuid",
  "camera_id": "cam-01",
  "type": "close_contact | fast_arms | person_down | vehicle_impact",
  "track_ids": [12, 15],
  "frame_ts": "2026-11-20T22:14:03.200Z",
  "window_s": 3.0,
  "features": {
    "min_distance_ratio": 0.35,
    "wrist_speed_max": 2.4,
    "duration_s": 1.8,
    "aspect_ratio_change": 1.7
  },
  "keyframes_jpeg_base64": ["<JPEG ≤ 640 px, < 150 Ko>"]
}
```

`features` contient les **mesures brutes**, pas la décision. Le hub applique ses seuils : je peux améliorer l'extraction sans changer ses règles, et il peut régler les seuils sans me redéployer.

### 5.4 Demande de clip (reçue)

Topic : `surveillance/{site}/{camera_id}/clip-request` ; payload `{"request_id":"uuid","event_id":"uuid","from":"…Z","to":"…Z"}`. Réponse : fichier MP4 déposé via l'adaptateur de sortie convenu avec P1 (voir §7, semaine 7).

---

## 6. Configuration (variables d'environnement)

| Variable | Exemple | Rôle |
|---|---|---|
| `SITE` | `parking-nord` | Site |
| `CAMERA_ID` | `cam-01` | Identifiant de la caméra |
| `FOG_NODE` | `edge-1` | Nom du nœud |
| `SOURCE` | `file:samples/person.mp4` / `webcam:0` / `rtsp://…` | Source vidéo |
| `FPS_LIMIT` | `5` | Images traitées par seconde |
| `INPUT_SIZE` | `640` (320 en repli) | Taille d'entrée YOLO |
| `CONFIDENCE` | `0.4` | Seuil de détection |
| `TRACKER` | `bytetrack.yaml` | Configuration du tracker |
| `ZONES_FILE` | `config/cam-01.zones.yaml` | Polygones |
| `MQTT_HOST` / `MQTT_PORT` | `hub` / `1883` | Courtier du hub |
| `POSE_ENABLED` | `true` | Active la pose |
| `POSE_WINDOW_S` | `3` | Fenêtre de pose après déclenchement |
| `BUFFER_SECONDS` | `10` | Longueur du tampon vidéo |
| `OUTBOX_PATH` | `/data/outbox.db` | Tampon SQLite |
| `ALARM_MODE` | `console` / `gpio` / `screen` | Alarme locale |

Tout est lu dans `config.py` (validation au démarrage, erreur claire si manquant) et listé dans `.env.example` pour P3.

---

## 7. Plan semaine par semaine

Méthode TDD à chaque tâche : test qui échoue (`test:`), code minimal (`feat:`), nettoyage (`refactor:`). Une branche dure 2 jours maximum : `feat/edge-<sujet>`. PR de moins de 400 lignes.

### Semaine 1 – Faire tourner la détection et mesurer

**Objectif : savoir ce que la machine edge peut faire.**

- [ ] Installer l'environnement : Python 3.12, `pip install ultralytics opencv-python-headless`.
- [ ] `scripts/download_models.sh` : télécharge `yolov8n.pt` et `yolov8n-pose.pt` dans `models/`.
- [ ] Lancer YOLOv8n sur une vidéo d'exemple (script jetable, pas encore dans le dépôt).
- [ ] `scripts/benchmark_fps.py` : mesure **images/s, ms par image, CPU et RAM** pour 4 modes sur la **machine cible réelle** :
  1. détection seule à 640 puis 320 ;
  2. détection + ByteTrack ;
  3. pose seule ;
  4. détection + tracking + pose (pire cas).
- [ ] Poster le tableau de résultats dans le chat et le mettre dans `eval/README.md`.
- [ ] **Décision à prendre avec P1 et P3** : où tourne la pose (edge par défaut, ou hub via recadrages si l'edge fait moins de 3 images/s en pose).
- [ ] Filmer ou récupérer les premières vidéos de `eval/videos/` (voir §9) ; liste complète des 8 scénarios et des responsabilités.
- [ ] Relire et approuver les contrats v2 de P1 ; ouvrir la PR du schéma de candidats (§5.3).

**Terminé quand** : benchmark publié, décision sur la pose notée dans un ADR court, contrats fusionnés.

### Semaine 2 – Squelette hexagonal, source vidéo, tracking

- [ ] `pyproject.toml` (ruff, black, mypy strict sur `domain/` et `application/`, pytest, pytest-cov).
- [ ] `domain/detection.py`, `domain/ports.py` (§4).
- [ ] `adapters/fakes.py` : `FakeVideoSource` (liste d'images), `FakeTracker` (pistes scriptées), `InMemoryPublisher`.
- [ ] `application/process_frame.py` avec test : une image → le publisher reçoit les pistes attendues.
- [ ] `adapters/opencv_source.py` : fichier vidéo d'abord ; respecte `FPS_LIMIT` (saute des images, ne les accumule pas).
- [ ] `adapters/yolo_tracker.py` : `model.track(frame, persist=True, tracker="bytetrack.yaml", classes=[0,2,3,5,7], conf=CONFIDENCE)` ; conversion vers `Track`. Les classes COCO : 0 person, 2 car, 3 motorcycle, 5 bus, 7 truck.
- [ ] Dockerfile mono-arch pour commencer ; donner à P3 la liste des variables (§6).
- [ ] `scripts/replay_video.py` : rejoue une vidéo en boucle comme caméra, utile pour toute l'équipe.

**Terminé quand** : `python -m fog_edge.main` lit `samples/person.mp4` et affiche des pistes avec des `track_id` stables ; couverture du domaine et de l'application à 80 %.

### Semaine 3 – Zones, messages MQTT, premières mesures

- [ ] `domain/zones.py` : `Zone(name, kind, polygon)`, `point_in_polygon`, `bbox_overlaps_zone(bbox, zone, ratio)`. Tests : points dedans, dehors, sur le bord, polygone concave.
- [ ] Chargement YAML des zones, validation contre `zones.schema.json`.
- [ ] `domain/proximity.py` : `distance_ratio(a, b)` = distance entre centres divisée par la largeur moyenne des deux boîtes (indépendant de la distance caméra, en première approximation).
- [ ] `adapters/mqtt_publisher.py` : QoS 0 pour les pistes, last will `offline`, reconnexion automatique avec backoff, message `online` retained.
- [ ] Validation du message `tracks` contre le schéma (test de contrat, dans la CI).
- [ ] `metrics.py` : `frames_processed_total`, `fps`, `inference_ms`, `active_tracks`, `mqtt_connected` (export Prometheus sur `:9100/metrics`).
- [ ] Déposer 3 exemples dans `eval/samples/tracks-*.json` pour P1.

**Terminé quand** : le hub reçoit des pistes d'une vidéo via le Mosquitto de Compose ; P1 les consomme dans un test.

### Semaine 4 – Trois flux et robustesse

- [ ] Lancer 3 instances edge en parallèle (3 vidéos différentes) et vérifier le FPS tenu.
- [ ] Gestion des erreurs de source : perte de flux RTSP → tentative de reconnexion, métrique `source_up`, aucune exception non gérée.
- [ ] Stabilité des identifiants : mesurer le nombre de changements de `track_id` sur une vidéo où une personne passe derrière une voiture ; régler `track_buffer` et seuils du tracker (`bytetrack.yaml` copié dans `config/`).
- [ ] Test d'intégration : Mosquitto en conteneur, edge → publication → réception (testcontainers).
- [ ] `docs/` : section « Edge » dans `architecture.md` (envoyée à P1 pour relecture).

**Terminé quand** : 3 flux simultanés ≥ 5 images/s chacun, ou la valeur honnête mesurée est notée et `FPS_LIMIT` ajusté.

### Semaine 5 – Première alerte de bout en bout (pair-programming)

- [ ] Lancer l'edge contre la pile cloud et le hub de P1/P3.
- [ ] Vidéo de rôdeur → pistes → règle loitering du hub → alerte en base + photo MinIO.
- [ ] Noter les écarts de format et corriger côté adaptateurs, pas côté contrat (si le contrat doit changer : PR d'abord).
- [ ] Capture d'écran et logs pour le rapport.

**Terminé quand** : la première alerte apparaît dans le dashboard (jalon commun).

### Semaine 6 – Pose sur déclenchement

- [ ] `domain/trigger.py` : `should_run_pose(tracks, now)` vrai si
  - deux personnes avec `distance_ratio < 1.0`, ou
  - une personne proche (`distance_ratio < 1.0`) d'un véhicule en mouvement (vitesse du centre supérieure à un seuil).
  Avec **hystérésis** : une fois déclenchée, la pose tourne `POSE_WINDOW_S` secondes puis s'arrête ; refroidissement avant un nouveau déclenchement sur les mêmes pistes.
- [ ] `adapters/yolo_pose.py` : keypoints COCO (17 points) pour les personnes concernées, associés aux `track_id` par recouvrement de boîtes.
- [ ] `domain/pose_features.py` (tests avec poses synthétiques) :
  - **Vitesse des poignets** : déplacement des points 9 et 10 d'une image à l'autre, divisé par la longueur du torse (épaules 5/6 → hanches 11/12) puis par le temps ; donne une valeur sans unité indépendante de la distance.
  - **Personne au sol** : rapport largeur/hauteur de la boîte supérieur à 1,2 et axe épaules-hanches proche de l'horizontale, après avoir été vertical dans les 2 s précédentes.
  - **Contact rapproché** : `min_distance_ratio` sur la fenêtre et durée passée sous le seuil.
- [ ] `application/run_pose_on_trigger.py` : produit un `CandidateEvent` avec les `features`, 1 à 3 images clés (JPEG ≤ 640 px, < 150 Ko), publié en QoS 1.
- [ ] Test de contrat sur les candidats (CI).
- [ ] Mesurer le coût CPU de la pose seulement pendant la fenêtre ; l'ajouter aux métriques (`pose_active_seconds_total`).

**Terminé quand** : une vidéo de bagarre jouée produit au moins un candidat avec des `features` plausibles, et P1 peut déclencher une alerte `critical` côté hub.

### Semaine 7 – Tampon vidéo, clips, multi-arch, K3s

- [ ] `domain/ring_buffer.py` : tampon circulaire de `BUFFER_SECONDS` secondes, mémoire plafonnée (stocker les images en JPEG compressé, pas en tableaux bruts) ; tests : débordement, accès par intervalle de temps.
- [ ] `adapters/ffmpeg_clip_exporter.py` : MP4 H.264 depuis les images du tampon, 20 s max, < 10 Mo ; test sur une séquence synthétique.
- [ ] `application/export_clip.py` : réagit à `clip-request`, exporte de `from` à `to`, répond avec le chemin ou l'envoie selon la convention fixée avec P1 (protocole de transfert à acter par ADR : fichier via un petit endpoint HTTP du hub, ou dépôt sur un volume partagé).
- [ ] Sources webcam et RTSP dans `opencv_source.py` (variables d'environnement, reconnexion).
- [ ] **Dockerfile multi-architecture** (amd64 + arm64) : image `python:3.12-slim`, `opencv-python-headless`, modèles montés en volume ou téléchargés au premier démarrage ; build via `docker buildx` ; donner à P3 les ressources demandées et les variables.
- [ ] Test sur un vrai nœud K3s avec P3 ; vérifier : démarrage, accès caméra ou fichier, connexion au hub, métriques scrapées.

**Terminé quand** : un déploiement automatique (git push) met à jour un edge réel ; un clip de 20 s s'ouvre dans le dashboard pour une alerte du hub.

### Semaine 8 – Hors ligne, matériel, première évaluation

- [ ] `adapters/sqlite_buffer.py` : tampon pour les messages **qui comptent** (candidats QoS 1), survit à un redémarrage ; les pistes (QoS 0) ne sont pas conservées, juste les dernières secondes utiles.
- [ ] `application/publish_buffered.py` : au retour du hub, renvoyer dans l'ordre en gardant `frame_ts` d'origine ; métrique `outbox_size`.
- [ ] **Test hors ligne réel** : couper le réseau entre l'edge et le hub 10 minutes ; vérifier : pas de plantage, détection locale continue, alarme locale, aucun candidat perdu au retour.
- [ ] `adapters/local_alarm.py` : console, puis buzzer GPIO (Raspberry Pi) ou affichage écran selon matériel dispo ; déclenchée si le candidat est de type `person_down` ou `fast_arms` avec confiance élevée, **sans attendre le hub** (délai mesuré < 2 s).
- [ ] Première exécution de `eval/run_eval.py` sur toutes les vidéos ; rapport brut des rappels et fausses alertes.

**Terminé quand** : test hors ligne réussi et consigné dans le runbook (en lien avec P3), premières métriques d'évaluation produites.

### Semaine 9 – Réglage et fiabilité (gel en fin de semaine)

- [ ] Régler avec P1 : seuil de confiance, `FPS_LIMIT`, déclencheurs de pose, durées minimales ; chaque changement est justifié par un chiffre de `eval/`.
- [ ] Test avec **2 puis 3 caméras** simultanées sur de vrais nœuds ; mesurer FPS, CPU, latence edge → hub.
- [ ] Test de pannes avec P3 : tuer le pod edge, débrancher la caméra, redémarrer le hub ; relevés dans le runbook.
- [ ] Revue du code : mypy strict propre, couverture ≥ 80 % sur `domain/` et `application/`, aucune alerte Sonar bloquante.
- [ ] **Gel des fonctionnalités** en fin de semaine.

### Semaine 10 – Rapport et démo

- [ ] Rapport : benchmark, choix des modèles (YOLOv8n et YOLOv8n-pose), tableau d'évaluation, limites connues (occultations, nuit, pluie, caméras mal placées).
- [ ] Vidéos de secours pour les sorties de démo ; copie des fichiers `eval/videos` utiles sur une clé.
- [ ] Deux répétitions complètes des scènes 1, 2 et 3 (rôdeur, bagarre, coupure) depuis un dépôt propre.

---

## 8. Algorithmes en détail

### 8.1 Pistes et identifiants

- ByteTrack via Ultralytics ; configuration copiée dans `config/bytetrack.yaml`. Réglages à tester : `track_buffer` (30 par défaut, plus long pour les occultations derrière des voitures), `match_thresh`, `track_high_thresh`.
- Un changement d'identifiant ne doit pas casser le système : le hub tolère les changements (rôle de P1) mais je publie un champ optionnel `lost_ids_hint` si utile (à proposer en PR).

### 8.2 Zones

- Format YAML (contrat `zones.schema.json`), polygones en pixels de l'image **d'origine** (je rescale si `INPUT_SIZE` change).
- Une piste est « dans la zone » si le centre du bas de la boîte (les pieds pour une personne) est dans le polygone, pas le centre de la boîte entière.

### 8.3 Déclencheur de pose (économie de CPU)

```
chaque image :
  personnes = [t for t in tracks if label == person]
  proches = paires avec distance_ratio < 1.0
  si proches ou (personne proche d'un véhicule en mouvement) :
      si pas déjà actif et refroidissement terminé → démarrer fenêtre (3 s)
  si fenêtre active → pose sur les personnes concernées uniquement
  fin de fenêtre → un seul candidat par paire (cooldown 5 s)
```

### 8.4 Qualité des images clés

- Recadrage et redimensionnement à 640 px de large maximum, JPEG qualité 80 puis 60 si > 150 Ko.
- Choisir les images clés : première image du déclenchement, image du pic de vitesse, dernière image.
- Pas de visages stockés au-delà de l'envoi ; floutage **avant** envoi si un détecteur léger est disponible (bonus).

---

## 9. Évaluation (`eval/`)

### 9.1 Scénarios à filmer (au moins 8)

| # | Scénario | Attendu côté système |
|---|---|---|
| 1 | Passage normal d'un piéton | Aucune alerte |
| 2 | Groupe de personnes qui marchent ensemble | Aucune alerte (faux positif classique de proximité) |
| 3 | Personne qui rôde 30 s autour d'une voiture | `loitering` suspect |
| 4 | Personne qui fait le tour de 3 voitures | `loitering` suspect plus élevé |
| 5 | Bagarre jouée (2 personnes) | `violence` critique |
| 6 | Personne qui tombe seule (pas d'agresseur) | `person_down` seul, gravité basse |
| 7 | Voiture qui part après être restée garée | Pas de vol sans personne à proximité |
| 8 | Scène de nuit / mauvaise lumière | Alertes comme de jour, notés les écarts |

Prévoir variété : jour et nuit, angles différents, distances, voiture proche ou loin. Si les scènes de violence sont difficiles à jouer, compléter avec des séquences publiques pour la pose (citer les sources et licences dans `eval/README.md`).

### 9.2 Annotations

CSV par vidéo, une ligne par événement attendu :

```csv
video,start_s,end_s,event_type,min_severity
bagarre-01.mp4,12.0,19.5,violence,critical
rodeur-02.mp4,5.0,40.0,loitering,suspect
```

### 9.3 `run_eval.py`

1. Rejoue chaque vidéo dans toute la chaîne (edge → hub → collecte des alertes).
2. Pour chaque événement annoté : détecté ou non, délai entre `start_s` et l'alerte.
3. Pour chaque alerte non annotée : fausse alerte.
4. Sortie : tableau Markdown avec **rappel, précision, délai médian, fausses alertes par heure** par type et par gravité ; sauvegardé dans `eval/results/`.

Objectifs de départ : rappel ≥ 80 % sur les scénarios joués, moins de 5 fausses alertes `suspect` ou `critical` par heure sur les passages normaux, moins de 2 s entre l'événement et l'alarme locale.

---

## 10. Métriques exposées (Prometheus)

| Métrique | Usage |
|---|---|
| `frames_processed_total`, `fps` | Santé de la caméra (P3 : alerte si 0 pendant 30 s) |
| `inference_ms` (histogramme) | Charge du modèle |
| `active_tracks` | Compréhension de la scène |
| `pose_active_seconds_total` | Coût de la pose |
| `candidates_published_total{type}` | Nombre de candidats par type |
| `outbox_size` | Messages en attente (P3 : alerte si ça grossit) |
| `mqtt_connected`, `source_up` | État des connexions |

---

## 11. Docker et K3s (ce que je donne à P3)

- Image : `ghcr.io/<org>/fog-edge:<sha>`, multi-arch (amd64 + arm64).
- Volumes : `/data` (SQLite, clips temporaires), `/models` (poids), `/config` (zones).
- Ressources de départ : 1 CPU, 1 Go de RAM (à ajuster avec le benchmark) ; `readOnlyRootFilesystem` si possible.
- Accès caméra : variable `SOURCE` ; pour une webcam `/dev/video0` monté dans le pod, pour RTSP rien de spécial.
- Sondes : `/health` sur `:9100` (vivacité) ; prêt quand MQTT connecté ou tampon actif.
- Un release Helm par caméra (`camera_id`, `source`, zones), nœud choisi avec `nodeSelector: role=fog-edge`.

---

## 12. Définition de « terminé » (chaque tâche)

1. Tests écrits d'abord et qui passent ; CI verte.
2. Relu et fusionné par P1.
3. Fonctionne avec `make up` et avec `replay_video.py`.
4. README, contrat ou ADR mis à jour si le comportement ou un format change.
5. Si ça touche aux performances : benchmark relancé et chiffre noté.

---

## 13. Risques personnels et replis

| Risque | Premier signe | Repli |
|---|---|---|
| Pose trop lente sur l'edge | Moins de 3 images/s en mode pire cas (S1) | Pose uniquement sur déclenchement, `INPUT_SIZE=320`, ou envoi de recadrages au hub |
| Identifiants de pistes instables | Même passant, plusieurs `track_id` | `track_buffer` plus long, fusion simple par position/temps côté hub |
| Trop de faux positifs de proximité | Groupes qui marchent déclenchent la pose | Exiger une vitesse de poignets élevée **et** durée minimale ; ignorer les paires qui se déplacent à la même vitesse dans la même direction |
| Pas de vidéos de bagarre réalistes | Peu de scénarios en S3 | Séquences publiques + scènes jouées avec figurants (accord préalable), pose testée sur ces séquences |
| Caméra RTSP instable | Perte de flux en S7 | Reconnexion + métrique `source_up` ; webcam ou vidéo en démo |
| Matériel indisponible | Pas de Raspberry en S6 | Mini-PC ou portable comme nœud edge ; image amd64 d'abord |
| Retard cumulé | Fin de S6 sans candidats | Couper dans l'ordre : floutage, vol de voiture, clips ; garder pistes + zones + candidats + hors ligne |

---

## 14. Premières actions (cette semaine)

1. Installer Ultralytics et lancer YOLOv8n sur une vidéo ; noter les images/s.
2. Écrire `benchmark_fps.py` et exécuter les 4 modes sur la machine edge cible ; poster le tableau.
3. Lister les 8 scénarios d'`eval/`, décider qui joue et où filmer ; faire au moins 2 vidéos test.
4. Relire les contrats de P1 ; ouvrir la PR du schéma de candidats (§5.3) et demander l'ajout de `lost_ids_hint` si besoin.
5. Envoyer à P3 la liste des variables (§6) pour son `.env.example` et le Compose.
6. Écrire l'ADR « où tourne la pose » après le benchmark.

---

## 15. Checklist finale avant gel (fin S9)

- [ ] 3 edges tiennent ≥ 5 images/s (ou la valeur mesurée est documentée)
- [ ] Pistes, candidats et statut validés par les tests de contrat
- [ ] Hors ligne : 10 min sans hub, aucun candidat perdu, alarme locale OK
- [ ] Clips : export 20 s, < 10 Mo, visible dans le dashboard
- [ ] Couverture ≥ 80 % sur `domain/` et `application/`, mypy propre
- [ ] `eval/` : tableau de résultats final et seuils justifiés
- [ ] Image multi-arch publiée et déployée par GitOps sur un vrai nœud
- [ ] Métriques scrapées par Prometheus et visibles dans Grafana
