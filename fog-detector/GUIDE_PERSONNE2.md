# 📖 Guide Complet — Personne 2 : Fog / IA
## Projet `smart-surveillance`

> **Ton rôle :** Faire tourner YOLOv8n sur le nœud fog, transformer chaque image en alerte JSON valide, envoyer via MQTT, et garantir **zéro alerte perdue** même sans internet.
>
> **Ton dossier :** `fog-detector/` — tu en es seule responsable.

---

## 🧭 Table des matières

1. [Comment fonctionne l'architecture hexagonale](#1-comment-fonctionne-larchitecture-hexagonale)
2. [Le pipeline de détection illustré](#2-le-pipeline-de-détection-illustré)
3. [Le contrat que tu dois respecter](#3-le-contrat-que-tu-dois-respecter)
4. [Semaines 1–2 : La détection tourne](#4-semaines-12--la-détection-tourne)
5. [Semaines 3–4 : De l'image à l'événement MQTT](#5-semaines-34--de-limage-à-lévénement-mqtt)
6. [Semaine 5 : Première alerte de bout en bout](#6-semaine-5--première-alerte-de-bout-en-bout)
7. [Semaines 6–8 : Mode hors ligne et matériel](#7-semaines-68--mode-hors-ligne-et-matériel)
8. [Semaines 9–10 : Fiabilité et rendu](#8-semaines-910--fiabilité-et-rendu)
9. [Méthode Git pas à pas](#9-méthode-git-pas-à-pas)
10. [Scènes de démo dont tu es responsable](#10-scènes-de-démo-dont-tu-es-responsable)
11. [Risques et solutions de repli](#11-risques-et-solutions-de-repli)
12. [Résumé des fichiers à créer dans l'ordre](#12-résumé-des-fichiers-à-créer-dans-lordre)

---

## 1. Comment fonctionne l'architecture hexagonale

> L'architecture hexagonale = **séparer la logique métier** (le domaine) des outils externes
> (caméra, MQTT, SQLite...). Ça te permet de tester sans avoir de vraie caméra ni de vrai
> courtier MQTT.

```
┌──────────────────────────────────────────────────────┐
│                      DOMAINE                         │
│  (Python pur — aucune dépendance externe)            │
│                                                      │
│  detection.py   alert_event.py   cooldown.py         │
│  ports.py (interfaces : VideoSource, Detector...)    │
└──────────────┬───────────────────────────────────────┘
               │ implémenté par
               ▼
┌──────────────────────────────────────────────────────┐
│                    APPLICATION                       │
│  (cas d'usage — orchestre le domaine)                │
│                                                      │
│  process_frame.py     flush_outbox.py                │
└──────────────┬───────────────────────────────────────┘
               │ utilise
               ▼
┌──────────────────────────────────────────────────────┐
│                    ADAPTATEURS                       │
│  (branchements vers le monde réel)                   │
│                                                      │
│  opencv_source.py   yolo_detector.py                 │
│  mqtt_publisher.py  sqlite_outbox.py                 │
│  local_alarm.py                                      │
└──────────────────────────────────────────────────────┘
```

**Règle importante :** `domain/` n'importe **jamais** `cv2`, `ultralytics`, `paho`, `sqlite3`.
Ces outils restent dans `adapters/`. Le domaine ne connaît que Python pur.

---

## 2. Le pipeline de détection illustré

Voici ce qui se passe pour chaque image lue par la caméra :

```
📹 Caméra / Fichier vidéo / RTSP
        │
        ▼
[ opencv_source.py ]  → lit une image (frame)
        │
        ▼
[ yolo_detector.py ]  → YOLOv8n → liste de Detection(label, confidence, bbox)
        │
        ▼
[ process_frame.py ]  → filtre : garder seulement person / car / truck / motorcycle / bus
        │
        ▼
[ cooldown.py ]       → max 1 alerte par (caméra + type) toutes les N secondes
        │              (si trop tôt → on ignore)
        ▼
[ alert_event.py ]    → construit le JSON : photo JPEG ≤ 640px, < 150 Ko, UUID, heure UTC
        │
        ├──────────────────────────────────────┐
        ▼                                      ▼
[ local_alarm.py ]               [ mqtt_publisher.py ]
  alarme locale                    envoie via MQTT QoS 1
  (console/buzzer)                 si ça échoue → sqlite_outbox.py
```

**Règle d'or :** Le fog ne dépend **jamais** du cloud pour détecter.
Si MQTT est coupé → l'alarme locale part quand même → l'alerte attend dans l'outbox SQLite → elle est renvoyée dès que le réseau revient.

---

## 3. Le contrat que tu dois respecter

### 3.1 Format exact du message MQTT que tu envoies

Fichier de référence : `contracts/alert-event.schema.json`

```json
{
  "schema_version": 1,
  "event_id": "7b0f6f0e-5f5b-4f0e-9a3e-1c2d3e4f5a6b",
  "site": "parking-nord",
  "camera_id": "cam-01",
  "fog_node": "fog-1",
  "label": "person",
  "confidence": 0.87,
  "bbox": [120, 80, 340, 460],
  "detected_at": "2026-11-01T12:25:03Z",
  "photo_jpeg_base64": "<image JPEG encodée en base64>"
}
```

**Règles strictes (le cloud rejette si tu rates une) :**

| Champ | Règle |
|-------|-------|
| `schema_version` | Toujours `1` (entier) |
| `event_id` | UUID v4 généré par toi (`uuid.uuid4()`) |
| `site` | Minuscules + chiffres + tirets uniquement, ex: `parking-nord` |
| `camera_id` | Même format, ex: `cam-01` |
| `fog_node` | Même format, ex: `fog-1` |
| `label` | Seulement : `person`, `car`, `truck`, `motorcycle`, `bus` |
| `confidence` | Nombre entre 0 et 1 |
| `bbox` | Tableau de 4 entiers positifs `[x1, y1, x2, y2]` |
| `detected_at` | ISO 8601 UTC, doit finir par `Z` ex: `2026-11-01T12:25:03Z` |
| `photo_jpeg_base64` | JPEG en base64, max 640 px de large, max 150 Ko décodé (≈ 204 800 caractères) |

### 3.2 Topics MQTT

Fichier de référence : `contracts/mqtt-topics.md`

| Topic | Usage | Retained |
|-------|-------|----------|
| `surveillance/{site}/{camera_id}/alerts` | Envoyer une alerte | Non |
| `surveillance/{site}/{fog_node}/status` | Statut du nœud | **Oui** |

- Au démarrage, tu publies `"online"` sur le topic de statut
- Last will = `"offline"` (le courtier l'envoie si tu déconnectes brutalement)
- `client_id` = `fog-{fog_node}` (ex: `fog-fog-1`)
- `clean_session = False` (pour ne pas rater les messages pendant une déconnexion)
- Reconnexion automatique : de 1 s à 30 s

---

## 4. Semaines 1–2 : La détection tourne

### 🎯 Objectif de fin de semaine 2

> YOLO détecte sur une vidéo d'exemple, tu as posté le benchmark dans le chat,
> et le squelette hexagonal existe avec des tests qui passent.

---

### Étape 1 — Préparer l'environnement

Le projet utilise un **venv dédié** dans `fog-detector/.venv` (déjà créé).

```powershell
cd c:\Users\Donia\Desktop\smart-surveillance\fog-detector
.venv\Scripts\Activate.ps1         # activer le venv
pip install ultralytics opencv-python paho-mqtt pytest pytest-cov jsonschema psutil
```

Vérifie que ça marche :
```powershell
python -c "from ultralytics import YOLO; print('Ultralytics OK')"
python -c "import cv2; print('OpenCV', cv2.__version__)"
```

---

### Étape 2 — Télécharger le modèle et lancer le benchmark

Le script benchmark existe déjà dans `fog-detector/scripts/benchmark_fps.py`.

```powershell
# Depuis fog-detector/ avec le venv activé

# Télécharger le modèle automatiquement
python -c "from ultralytics import YOLO; YOLO('yolov8n.pt')"
# Le modèle se télécharge dans le dossier courant → le déplacer dans models/
Move-Item yolov8n.pt models\yolov8n.pt

# Lancer le benchmark (mesure images/s et CPU)
python scripts/benchmark_fps.py samples/person.mp4 640
```

Le résultat ressemble à :
```
images: 124  fps: 8.3  inférence moy: 118 ms  p95: 145 ms  CPU: 62%
```

> **IMPORTANT : Poste ce résultat dans le chat de groupe dès la semaine 1.**
> C'est le premier jalon collectif. Si tu as moins de 2 images/s → voir section Risques.

---

### Étape 3 — Préparer les vidéos de test

```
fog-detector/samples/
├── person.mp4    ← une personne qui marche (15-30 secondes)
├── car.mp4       ← une voiture
└── empty.mp4     ← scène vide (pour tester les faux positifs)
```

Si tu n'as pas de vraies vidéos, enregistre avec ta webcam ou télécharge des vidéos libres de droits.

---

### Étape 4 — Créer le squelette hexagonal (méthode TDD)

> **Méthode TDD :** Pour chaque fichier, commence par écrire le test qui **échoue**, puis
> écris le code minimal qui le fait passer, puis nettoie. L'historique Git doit montrer
> `test:` **avant** `feat:`.

#### `src/fog_detector/domain/detection.py`

```python
from dataclasses import dataclass

ALLOWED_LABELS = frozenset({"person", "car", "truck", "motorcycle", "bus"})

@dataclass(frozen=True)
class Detection:
    """Une détection brute retournée par YOLO."""
    label: str
    confidence: float       # entre 0.0 et 1.0
    bbox: tuple[int, int, int, int]   # (x1, y1, x2, y2)

    def is_relevant(self) -> bool:
        """Vrai si le label fait partie des types surveillés."""
        return self.label in ALLOWED_LABELS
```

#### `tests/unit/test_detection.py`

```python
from fog_detector.domain.detection import Detection, ALLOWED_LABELS

def test_person_is_relevant():
    d = Detection(label="person", confidence=0.9, bbox=(0, 0, 100, 200))
    assert d.is_relevant() is True

def test_dog_is_not_relevant():
    d = Detection(label="dog", confidence=0.9, bbox=(0, 0, 100, 200))
    assert d.is_relevant() is False

def test_all_allowed_labels_are_relevant():
    for label in ("person", "car", "truck", "motorcycle", "bus"):
        d = Detection(label=label, confidence=0.5, bbox=(0, 0, 10, 10))
        assert d.is_relevant(), f"{label} devrait être pertinent"
```

Lancer les tests :
```powershell
pytest tests/unit/test_detection.py -v
```

---

#### `src/fog_detector/domain/ports.py`

```python
from abc import ABC, abstractmethod
from typing import Iterator
from .detection import Detection

class VideoSource(ABC):
    """Fournit des images une à une."""
    @abstractmethod
    def frames(self) -> Iterator:
        ...

class Detector(ABC):
    """Détecte des objets dans une image."""
    @abstractmethod
    def detect(self, frame) -> list[Detection]:
        ...

class EventPublisher(ABC):
    """Publie un événement d'alerte."""
    @abstractmethod
    def publish(self, event: dict) -> None:
        ...

class Outbox(ABC):
    """Tampon local pour les alertes non envoyées."""
    @abstractmethod
    def store(self, event: dict) -> None:
        ...
    @abstractmethod
    def pending(self) -> list[dict]:
        ...
    @abstractmethod
    def delete(self, event_id: str) -> None:
        ...

class LocalAlarm(ABC):
    """Déclenche une alarme locale (console, buzzer...)."""
    @abstractmethod
    def trigger(self, detection: Detection) -> None:
        ...
```

---

#### `src/fog_detector/adapters/opencv_source.py`

```python
import cv2
from typing import Iterator
from fog_detector.domain.ports import VideoSource

class OpenCVSource(VideoSource):
    def __init__(self, source: str | int):
        # source = chemin de fichier, 0 pour webcam, ou URL RTSP
        self._source = source

    def frames(self) -> Iterator:
        cap = cv2.VideoCapture(self._source)
        try:
            while True:
                ok, frame = cap.read()
                if not ok:
                    break
                yield frame
        finally:
            cap.release()
```

---

#### `src/fog_detector/adapters/yolo_detector.py`

```python
from ultralytics import YOLO
from fog_detector.domain.detection import Detection
from fog_detector.domain.ports import Detector

class YOLODetector(Detector):
    def __init__(self, model_path: str = "models/yolov8n.pt", confidence: float = 0.5):
        self._model = YOLO(model_path)
        self._confidence = confidence

    def detect(self, frame) -> list[Detection]:
        results = self._model.predict(frame, verbose=False, conf=self._confidence)
        detections = []
        for r in results:
            for box in r.boxes:
                label = r.names[int(box.cls)]
                x1, y1, x2, y2 = (int(v) for v in box.xyxy[0])
                detections.append(Detection(
                    label=label,
                    confidence=float(box.conf),
                    bbox=(x1, y1, x2, y2),
                ))
        return detections
```

**Test avec un faux détecteur (mock) — pas besoin d'un vrai modèle :**

```python
# tests/unit/test_yolo_detector_fake.py
from fog_detector.domain.detection import Detection
from fog_detector.domain.ports import Detector

class FakeDetector(Detector):
    """Faux détecteur pour les tests — retourne toujours la même liste."""
    def __init__(self, detections: list[Detection]):
        self._detections = detections

    def detect(self, frame) -> list[Detection]:
        return self._detections

def test_fake_detector_returns_expected():
    d = Detection("person", 0.9, (0, 0, 50, 100))
    detector = FakeDetector([d])
    result = detector.detect(frame=None)
    assert len(result) == 1
    assert result[0].label == "person"
```

---

## 5. Semaines 3–4 : De l'image à l'événement MQTT

### 🎯 Objectif de fin de semaine 4

> La sortie du fog passe le test de contrat de l'API.
> Un événement JSON valide et complet est publié sur MQTT.

---

### Étape 5 — Le délai anti-répétition (`cooldown.py`)

```python
# src/fog_detector/domain/cooldown.py
import time

class CooldownTracker:
    """Limite à 1 alerte par (caméra, type) toutes les N secondes."""

    def __init__(self, cooldown_seconds: float = 30.0):
        self._cooldown = cooldown_seconds
        self._last_seen: dict[tuple[str, str], float] = {}

    def should_alert(self, camera_id: str, label: str) -> bool:
        key = (camera_id, label)
        now = time.monotonic()
        last = self._last_seen.get(key, 0.0)
        if now - last >= self._cooldown:
            self._last_seen[key] = now
            return True
        return False
```

**Tests TDD :**

```python
# tests/unit/test_cooldown.py
from fog_detector.domain.cooldown import CooldownTracker

def test_first_detection_always_alerts():
    tracker = CooldownTracker(cooldown_seconds=30)
    assert tracker.should_alert("cam-01", "person") is True

def test_second_detection_within_cooldown_is_ignored():
    tracker = CooldownTracker(cooldown_seconds=30)
    tracker.should_alert("cam-01", "person")   # première fois
    assert tracker.should_alert("cam-01", "person") is False  # trop tôt

def test_different_labels_have_independent_cooldowns():
    tracker = CooldownTracker(cooldown_seconds=30)
    tracker.should_alert("cam-01", "person")
    # un "car" sur la même caméra doit quand même alerter
    assert tracker.should_alert("cam-01", "car") is True

def test_different_cameras_have_independent_cooldowns():
    tracker = CooldownTracker(cooldown_seconds=30)
    tracker.should_alert("cam-01", "person")
    assert tracker.should_alert("cam-02", "person") is True
```

---

### Étape 6 — Construire l'événement d'alerte (`alert_event.py`)

```python
# src/fog_detector/domain/alert_event.py
import uuid, base64, datetime
import cv2
from .detection import Detection

MAX_WIDTH_PX = 640
MAX_SIZE_BYTES = 150_000

def build_alert_event(
    detection: Detection,
    frame,              # image numpy (BGR, depuis OpenCV)
    camera_id: str,
    site: str,
    fog_node: str,
) -> dict:
    """Construit le dict conforme à alert-event.schema.json."""

    # 1. Redimensionner la photo si trop large
    h, w = frame.shape[:2]
    if w > MAX_WIDTH_PX:
        scale = MAX_WIDTH_PX / w
        frame = cv2.resize(frame, (MAX_WIDTH_PX, int(h * scale)))

    # 2. Encoder en JPEG avec compression si trop lourd
    quality = 85
    while True:
        _, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, quality])
        if len(buf) <= MAX_SIZE_BYTES or quality <= 20:
            break
        quality -= 10

    photo_b64 = base64.b64encode(buf.tobytes()).decode("ascii")

    return {
        "schema_version": 1,
        "event_id": str(uuid.uuid4()),
        "site": site,
        "camera_id": camera_id,
        "fog_node": fog_node,
        "label": detection.label,
        "confidence": round(float(detection.confidence), 4),
        "bbox": list(detection.bbox),
        "detected_at": datetime.datetime.now(datetime.timezone.utc)
                           .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "photo_jpeg_base64": photo_b64,
    }
```

**Test de contrat (vérifie contre le vrai schéma JSON) :**

```python
# tests/unit/test_alert_event_contract.py
import json, jsonschema, numpy as np
from pathlib import Path
from fog_detector.domain.alert_event import build_alert_event
from fog_detector.domain.detection import Detection

SCHEMA = json.loads(
    Path("contracts/alert-event.schema.json").read_text(encoding="utf-8")
)

def _fake_frame():
    """Image noire 800x600 pour les tests."""
    return np.zeros((600, 800, 3), dtype=np.uint8)

def test_event_is_valid_against_schema():
    d = Detection("person", 0.87, (120, 80, 340, 460))
    event = build_alert_event(d, _fake_frame(), "cam-01", "parking-nord", "fog-1")
    jsonschema.validate(instance=event, schema=SCHEMA)  # lève une exception si invalide

def test_photo_is_within_size_limit():
    d = Detection("car", 0.75, (0, 0, 200, 150))
    event = build_alert_event(d, _fake_frame(), "cam-01", "site-a", "fog-1")
    import base64
    photo_bytes = base64.b64decode(event["photo_jpeg_base64"])
    assert len(photo_bytes) <= 150_000

def test_detected_at_ends_with_Z():
    d = Detection("person", 0.9, (0, 0, 10, 10))
    event = build_alert_event(d, _fake_frame(), "cam-01", "site-a", "fog-1")
    assert event["detected_at"].endswith("Z")

def test_label_must_be_in_allowed_set():
    d = Detection("person", 0.9, (0, 0, 10, 10))
    event = build_alert_event(d, _fake_frame(), "cam-01", "site-a", "fog-1")
    assert event["label"] in ("person", "car", "truck", "motorcycle", "bus")
```

---

### Étape 7 — L'alarme locale (`local_alarm.py`)

```python
# src/fog_detector/adapters/local_alarm.py
from fog_detector.domain.detection import Detection
from fog_detector.domain.ports import LocalAlarm

class ConsoleAlarm(LocalAlarm):
    """Alarme simple : affiche dans la console (d'abord)."""
    def trigger(self, detection: Detection) -> None:
        print(f"ALERTE : {detection.label} detecte ! "
              f"(confiance : {detection.confidence:.0%})")
```

---

### Étape 8 — Le publisher MQTT (`mqtt_publisher.py`)

```python
# src/fog_detector/adapters/mqtt_publisher.py
import json
import paho.mqtt.client as mqtt
from fog_detector.domain.ports import EventPublisher

class MQTTPublisher(EventPublisher):
    def __init__(self, host: str, port: int, site: str, camera_id: str, fog_node: str):
        self._site = site
        self._camera_id = camera_id
        self._fog_node = fog_node
        self._alert_topic = f"surveillance/{site}/{camera_id}/alerts"
        self._status_topic = f"surveillance/{site}/{fog_node}/status"

        self._client = mqtt.Client(
            client_id=f"fog-{fog_node}",
            clean_session=False,
        )
        # Last will = "offline" envoye par le courtier si on deconnecte brutalement
        self._client.will_set(self._status_topic, "offline", qos=1, retain=True)

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect

        # Reconnexion automatique de 1s a 30s
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.connect_async(host, port, keepalive=30)
        self._client.loop_start()

    def _on_connect(self, client, userdata, flags, rc):
        print(f"MQTT connecte (rc={rc})")
        client.publish(self._status_topic, "online", qos=1, retain=True)

    def _on_disconnect(self, client, userdata, rc):
        print(f"MQTT deconnecte (rc={rc}), reconnexion automatique...")

    def publish(self, event: dict) -> None:
        payload = json.dumps(event, ensure_ascii=False)
        result = self._client.publish(self._alert_topic, payload, qos=1)
        result.wait_for_publish(timeout=5.0)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"Echec publication MQTT : {result.rc}")

    def stop(self):
        self._client.publish(self._status_topic, "offline", qos=1, retain=True)
        self._client.loop_stop()
        self._client.disconnect()
```

---

### Étape 9 — Le cas d'usage principal (`process_frame.py`)

```python
# src/fog_detector/application/process_frame.py
from fog_detector.domain.cooldown import CooldownTracker
from fog_detector.domain.alert_event import build_alert_event
from fog_detector.domain.ports import Detector, EventPublisher, Outbox, LocalAlarm

class FrameProcessor:
    def __init__(
        self,
        detector: Detector,
        publisher: EventPublisher,
        outbox: Outbox,
        alarm: LocalAlarm,
        cooldown: CooldownTracker,
        camera_id: str,
        site: str,
        fog_node: str,
    ):
        self._detector = detector
        self._publisher = publisher
        self._outbox = outbox
        self._alarm = alarm
        self._cooldown = cooldown
        self._camera_id = camera_id
        self._site = site
        self._fog_node = fog_node

    def process(self, frame) -> None:
        """Traite une image : detecte, filtre, alerte, publie."""
        detections = self._detector.detect(frame)

        for detection in detections:
            # 1. Filtrer : seulement les labels autorises
            if not detection.is_relevant():
                continue

            # 2. Anti-repetition
            if not self._cooldown.should_alert(self._camera_id, detection.label):
                continue

            # 3. Alarme locale (toujours, meme sans internet)
            self._alarm.trigger(detection)

            # 4. Construire et envoyer l'evenement
            event = build_alert_event(
                detection, frame,
                self._camera_id, self._site, self._fog_node
            )
            try:
                self._publisher.publish(event)
            except Exception as e:
                # 5. Si MQTT echoue -> stocker dans l'outbox
                print(f"MQTT indisponible, alerte mise en attente : {e}")
                self._outbox.store(event)
```

**Tests de `process_frame` avec des faux adaptateurs (aucune dépendance externe) :**

```python
# tests/unit/test_process_frame.py
import numpy as np
from fog_detector.domain.detection import Detection
from fog_detector.domain.cooldown import CooldownTracker
from fog_detector.domain.ports import Detector, EventPublisher, Outbox, LocalAlarm
from fog_detector.application.process_frame import FrameProcessor

class FakeDetector(Detector):
    def __init__(self, results): self._results = results
    def detect(self, frame): return self._results

class FakePublisher(EventPublisher):
    def __init__(self): self.published = []
    def publish(self, event): self.published.append(event)

class FailingPublisher(EventPublisher):
    def publish(self, event): raise RuntimeError("MQTT down")

class FakeOutbox(Outbox):
    def __init__(self): self.stored = []
    def store(self, event): self.stored.append(event)
    def pending(self): return self.stored
    def delete(self, event_id): pass

class FakeAlarm(LocalAlarm):
    def __init__(self): self.triggered = []
    def trigger(self, d): self.triggered.append(d)

def _black_frame():
    return np.zeros((480, 640, 3), dtype=np.uint8)

def _make_processor(detector, publisher, outbox=None):
    return FrameProcessor(
        detector=detector,
        publisher=publisher,
        outbox=outbox or FakeOutbox(),
        alarm=FakeAlarm(),
        cooldown=CooldownTracker(cooldown_seconds=0),  # pas de delai pour les tests
        camera_id="cam-01",
        site="test-site",
        fog_node="fog-1",
    )

def test_person_triggers_publish():
    detector = FakeDetector([Detection("person", 0.9, (0, 0, 50, 100))])
    publisher = FakePublisher()
    proc = _make_processor(detector, publisher)
    proc.process(_black_frame())
    assert len(publisher.published) == 1
    assert publisher.published[0]["label"] == "person"

def test_dog_is_ignored():
    detector = FakeDetector([Detection("dog", 0.95, (0, 0, 50, 100))])
    publisher = FakePublisher()
    proc = _make_processor(detector, publisher)
    proc.process(_black_frame())
    assert len(publisher.published) == 0

def test_mqtt_failure_stores_in_outbox():
    detector = FakeDetector([Detection("car", 0.8, (0, 0, 50, 100))])
    outbox = FakeOutbox()
    proc = _make_processor(detector, FailingPublisher(), outbox)
    proc.process(_black_frame())
    assert len(outbox.stored) == 1
    assert outbox.stored[0]["label"] == "car"

def test_alarm_triggers_even_when_mqtt_fails():
    detector = FakeDetector([Detection("truck", 0.8, (0, 0, 50, 100))])
    alarm = FakeAlarm()
    proc = FrameProcessor(
        detector=detector,
        publisher=FailingPublisher(),
        outbox=FakeOutbox(),
        alarm=alarm,
        cooldown=CooldownTracker(cooldown_seconds=0),
        camera_id="cam-01", site="test-site", fog_node="fog-1",
    )
    proc.process(_black_frame())
    assert len(alarm.triggered) == 1  # l'alarme locale part toujours
```

---

## 6. Semaine 5 : Première alerte de bout en bout

### 🎯 Objectif

> Une vidéo d'exemple joue → une alerte apparaît dans la base de P1
> et la photo est dans MinIO.

### `src/fog_detector/config.py`

```python
import os

class Config:
    CAMERA_ID: str        = os.getenv("CAMERA_ID", "cam-01")
    SITE: str             = os.getenv("SITE", "parking-nord")
    FOG_NODE: str         = os.getenv("FOG_NODE", "fog-1")
    SOURCE: str           = os.getenv("SOURCE", "samples/person.mp4")
    FPS_LIMIT: int        = int(os.getenv("FPS_LIMIT", "1"))
    CONFIDENCE: float     = float(os.getenv("CONFIDENCE", "0.5"))
    COOLDOWN_SECONDS: float = float(os.getenv("COOLDOWN_SECONDS", "30"))
    MQTT_HOST: str        = os.getenv("MQTT_HOST", "localhost")
    MQTT_PORT: int        = int(os.getenv("MQTT_PORT", "1883"))
```

### `src/fog_detector/main.py`

```python
from fog_detector.config import Config
from fog_detector.domain.cooldown import CooldownTracker
from fog_detector.adapters.opencv_source import OpenCVSource
from fog_detector.adapters.yolo_detector import YOLODetector
from fog_detector.adapters.mqtt_publisher import MQTTPublisher
from fog_detector.adapters.sqlite_outbox import SQLiteOutbox
from fog_detector.adapters.local_alarm import ConsoleAlarm
from fog_detector.application.process_frame import FrameProcessor
from fog_detector.application.flush_outbox import flush_outbox

def main():
    cfg = Config()

    source    = OpenCVSource(cfg.SOURCE)
    detector  = YOLODetector("models/yolov8n.pt", cfg.CONFIDENCE)
    publisher = MQTTPublisher(
        cfg.MQTT_HOST, cfg.MQTT_PORT,
        cfg.SITE, cfg.CAMERA_ID, cfg.FOG_NODE
    )
    outbox    = SQLiteOutbox("fog_outbox.db")
    alarm     = ConsoleAlarm()
    cooldown  = CooldownTracker(cooldown_seconds=cfg.COOLDOWN_SECONDS)

    processor = FrameProcessor(
        detector, publisher, outbox, alarm, cooldown,
        cfg.CAMERA_ID, cfg.SITE, cfg.FOG_NODE
    )

    print(f"Fog demarre — source: {cfg.SOURCE}")
    frame_count = 0
    for frame in source.frames():
        frame_count += 1
        if frame_count % max(1, cfg.FPS_LIMIT) == 0:
            processor.process(frame)
        # Vider l'outbox en arriere-plan toutes les 60 frames
        if frame_count % 60 == 0:
            flush_outbox(outbox, publisher)

if __name__ == "__main__":
    main()
```

Lancer le fog :
```powershell
cd fog-detector
.venv\Scripts\Activate.ps1

# Variables d'environnement
$env:SITE       = "parking-nord"
$env:CAMERA_ID  = "cam-01"
$env:FOG_NODE   = "fog-1"
$env:MQTT_HOST  = "localhost"
$env:SOURCE     = "samples/person.mp4"

python -m fog_detector.main
```

---

## 7. Semaines 6–8 : Mode hors ligne et matériel

### Étape 10 — L'outbox SQLite (`sqlite_outbox.py`)

```python
# src/fog_detector/adapters/sqlite_outbox.py
import sqlite3, json
from fog_detector.domain.ports import Outbox

class SQLiteOutbox(Outbox):
    """Tampon persistant : survit aux redemarrages."""

    def __init__(self, db_path: str = "fog_outbox.db"):
        self._db = db_path
        self._init_db()

    def _init_db(self):
        with sqlite3.connect(self._db) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS outbox (
                    event_id  TEXT PRIMARY KEY,
                    payload   TEXT NOT NULL,
                    stored_at TEXT DEFAULT (datetime('now'))
                )
            """)

    def store(self, event: dict) -> None:
        with sqlite3.connect(self._db) as conn:
            conn.execute(
                "INSERT OR IGNORE INTO outbox (event_id, payload) VALUES (?, ?)",
                (event["event_id"], json.dumps(event))
            )

    def pending(self) -> list[dict]:
        with sqlite3.connect(self._db) as conn:
            rows = conn.execute(
                "SELECT payload FROM outbox ORDER BY stored_at"
            ).fetchall()
        return [json.loads(r[0]) for r in rows]

    def delete(self, event_id: str) -> None:
        with sqlite3.connect(self._db) as conn:
            conn.execute("DELETE FROM outbox WHERE event_id = ?", (event_id,))

    def size(self) -> int:
        with sqlite3.connect(self._db) as conn:
            return conn.execute("SELECT COUNT(*) FROM outbox").fetchone()[0]
```

### Étape 11 — Renvoyer les alertes en attente (`flush_outbox.py`)

```python
# src/fog_detector/application/flush_outbox.py
import time
from fog_detector.domain.ports import Outbox, EventPublisher

def flush_outbox(outbox: Outbox, publisher: EventPublisher) -> int:
    """
    Tente de renvoyer toutes les alertes en attente, dans l'ordre.
    Retourne le nombre d'alertes envoyees avec succes.
    IMPORTANT : detected_at d'origine est conserve (pas modifie).
    """
    sent = 0
    for event in outbox.pending():
        try:
            publisher.publish(event)
            outbox.delete(event["event_id"])
            sent += 1
            time.sleep(0.1)   # eviter de spammer le courtier
        except Exception as e:
            print(f"Outbox: impossible d'envoyer {event['event_id']}: {e}")
            break  # arreter des le premier echec (ordre garanti)
    if sent:
        print(f"Outbox: {sent} alerte(s) envoyee(s)")
    return sent
```

**Tests :**

```python
# tests/unit/test_flush_outbox.py
from fog_detector.domain.ports import Outbox, EventPublisher
from fog_detector.application.flush_outbox import flush_outbox

class InMemoryOutbox(Outbox):
    def __init__(self, events):
        self._events = list(events)
        self.deleted = []
    def store(self, e): self._events.append(e)
    def pending(self): return list(self._events)
    def delete(self, eid):
        self._events = [e for e in self._events if e["event_id"] != eid]
        self.deleted.append(eid)

class OkPublisher(EventPublisher):
    def __init__(self): self.received = []
    def publish(self, e): self.received.append(e)

class FailPublisher(EventPublisher):
    def publish(self, e): raise RuntimeError("down")

def _event(eid):
    return {"event_id": eid, "label": "person", "detected_at": "2026-01-01T00:00:00Z"}

def test_flush_sends_all_and_clears():
    outbox = InMemoryOutbox([_event("aaa"), _event("bbb")])
    pub = OkPublisher()
    sent = flush_outbox(outbox, pub)
    assert sent == 2
    assert len(outbox.pending()) == 0

def test_flush_stops_on_first_failure():
    outbox = InMemoryOutbox([_event("aaa"), _event("bbb")])
    sent = flush_outbox(outbox, FailPublisher())
    assert sent == 0
    assert len(outbox.pending()) == 2  # rien n'a ete supprime

def test_detected_at_is_preserved():
    original_time = "2026-01-01T10:00:00Z"
    event = _event("aaa")
    event["detected_at"] = original_time
    outbox = InMemoryOutbox([event])
    pub = OkPublisher()
    flush_outbox(outbox, pub)
    assert pub.received[0]["detected_at"] == original_time
```

**Test hors ligne réel (semaine 8) :**

```
1. Lancer le fog (python -m fog_detector.main)
2. Désactiver le wifi / déconnecter Ethernet
3. Attendre 10 minutes
   → vérifier : "MQTT indisponible" s'affiche dans la console
   → vérifier : l'alarme locale continue de sonner
4. Reconnecter le réseau
5. Vérifier que TOUTES les alertes arrivent en base chez P1 avec leur detected_at d'origine
6. Vérifier : aucun doublon dans le dashboard de P1
```

---

### Étape 12 — Le Dockerfile multi-architecture

```dockerfile
# fog-detector/Dockerfile
FROM python:3.12-slim AS base

WORKDIR /app

# Dependances systeme pour OpenCV
RUN apt-get update && apt-get install -y \
    libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install --no-cache-dir -e ".[prod]"

COPY src/  src/
COPY models/ models/
COPY samples/ samples/

CMD ["python", "-m", "fog_detector.main"]
```

Variables d'environnement à communiquer à P3 pour le chart Helm :

```
CAMERA_ID      # identifiant de la caméra
SITE           # identifiant du lieu
FOG_NODE       # nom du noeud fog
SOURCE         # "0" pour webcam, chemin fichier, ou URL RTSP
FPS_LIMIT      # nombre de frames analysées par seconde
CONFIDENCE     # seuil de confiance YOLO (0.0 à 1.0)
COOLDOWN_SECONDS  # délai anti-répétition en secondes
MQTT_HOST      # adresse du courtier Mosquitto (fourni par P3)
MQTT_PORT      # port Mosquitto (défaut: 1883)
```

---

## 8. Semaines 9–10 : Fiabilité et rendu

### Check-list de fin de projet

- [ ] Test avec **2 nœuds fog** simultanés et **2 caméras** différentes
- [ ] Métrique `outbox_size` visible dans Grafana (P3 te configure un ServiceMonitor)
- [ ] Rapport rédigé avec :
  - Résultats du benchmark (images/s, CPU, mémoire)
  - Justification du choix de YOLOv8n vs YOLOv8s
  - Graphes ou captures des métriques
- [ ] **Vidéos de secours** enregistrées pour la démo (au cas où la caméra tombe en panne le jour J)

### `src/fog_detector/metrics.py`

```python
# Métriques Prometheus exposées (utilisées par P3 pour Grafana)
# À intégrer avec prometheus_client si disponible

import time

class Metrics:
    def __init__(self):
        self.frames_processed = 0
        self.alerts_sent = 0
        self.outbox_size = 0
        self._inference_times: list[float] = []

    def record_frame(self, inference_ms: float):
        self.frames_processed += 1
        self._inference_times.append(inference_ms)

    def record_alert_sent(self):
        self.alerts_sent += 1

    def update_outbox_size(self, size: int):
        self.outbox_size = size

    def fps(self, window: int = 30) -> float:
        # FPS sur les N dernières inférences
        if len(self._inference_times) < 2:
            return 0.0
        recent = self._inference_times[-window:]
        return 1000.0 / (sum(recent) / len(recent)) if recent else 0.0
```

---

## 9. Méthode Git pas à pas

### Workflow quotidien

```powershell
# 1. Toujours partir de main a jour
git switch main
git pull

# 2. Créer une branche courte (max 2 jours de vie)
git switch -c feat/fog-cooldown

# 3. Écrire d'abord le test qui échoue
# → créer tests/unit/test_cooldown.py
git add tests/unit/test_cooldown.py
git commit -m "test(fog): cooldown blocks second detection within window"
# → lancer pytest → voir l'échec (normal !)

# 4. Écrire le code minimal qui fait passer le test
# → créer src/fog_detector/domain/cooldown.py
git add src/fog_detector/domain/cooldown.py
git commit -m "feat(fog): add cooldown tracker per camera and label"

# 5. Pousser et ouvrir une PR
git push -u origin feat/fog-cooldown
# → ouvrir la PR sur GitHub → P1 la relit dans les 24 h → P1 fusionne
```

### Noms de branches valides

| Bon ✅ | Mauvais ❌ |
|--------|-----------|
| `feat/fog-cooldown` | `ma-branche` |
| `feat/fog-outbox-sqlite` | `fix` |
| `fix/fog-mqtt-reconnect` | `fog-detector-changes` |
| `chore/fog-dockerfile-multiarch` | `WIP` |

### Format des commits (Conventional Commits)

```
test(fog): <ce que le test vérifie>
feat(fog): <ce que le code fait>
fix(fog): <ce qui était cassé>
refactor(fog): <ce qui a été nettoyé>
docs(fog): <ce qui a été documenté>
chore(fog): <mise à jour de config, dépendances...>
```

### Cercle de relecture

```
Tu envoies tes PRs → P1 les relit sous 24 h → P1 fusionne (jamais toi)
Tu relis les PRs de P3 → sous 24 h → tu fusionnes (jamais P3)
contracts/ → les 3 personnes doivent approuver
```

---

## 10. Scènes de démo dont tu es responsable

### Scène 1 — Détection (co-responsable avec P1)

```
1. Faire passer une personne devant la caméra (ou lancer person.mp4)
2. Montrer :
   → < 1 seconde entre l'image et l'alarme locale (console/buzzer)
   → L'alerte et la photo apparaissent dans le dashboard de P1 en quelques secondes
```

### Scène 2 — Coupure réseau (tu es responsable seul·e)

```
1. Le fog tourne et détecte normalement
2. Couper le réseau (désactiver le wifi)
3. Montrer :
   → L'alarme locale continue de s'afficher dans la console
   → outbox_size augmente dans Grafana (P3 l'a configuré)
   → Pas de plantage du fog
```

### Scène 3 — Reconnexion (co-responsable avec P1)

```
1. Remettre le réseau après la scène 2
2. Montrer :
   → Les alertes en attente arrivent toutes chez P1
   → Aucun doublon dans le dashboard
   → Le detected_at correspond à l'heure de détection originale (pas l'heure de reconnexion)
```

---

## 11. Risques et solutions de repli

| Risque | Comment tu le détectes | Solution |
|--------|------------------------|----------|
| **YOLO trop lent** (< 2 img/s) | Résultat du benchmark semaine 1 | Passer `imgsz=320`, augmenter `FPS_LIMIT` pour analyser moins de frames |
| **Pas de caméra** | — | Utiliser `samples/person.mp4` ou `SOURCE=0` (webcam) — rien d'autre ne change |
| **Mosquitto inaccessible** | Logs MQTT "déconnecté" | L'outbox SQLite prend le relais automatiquement |
| **Trop de faux positifs** | Alertes intempestives | Augmenter `CONFIDENCE` (ex: `0.7`) et `COOLDOWN_SECONDS` (ex: `60`) |
| **Photo trop lourde** (> 150 Ko) | Test de contrat échoue | La compression JPEG automatique dans `alert_event.py` gère ça |
| **Alerte perdue à l'intégration** | Test de contrat semaine 3 échoue | Les tests de contrat tournent dans la CI dès la semaine 3 — une dérive apparaît en PR, pas à l'intégration finale |

---

## 12. Résumé des fichiers à créer dans l'ordre

```
SEMAINES 1-2 :
  src/fog_detector/domain/detection.py          ← Detection + ALLOWED_LABELS
  src/fog_detector/domain/ports.py              ← interfaces (VideoSource, Detector...)
  src/fog_detector/adapters/opencv_source.py    ← source vidéo (fichier d'abord)
  src/fog_detector/adapters/yolo_detector.py    ← Ultralytics YOLOv8n
  tests/unit/test_detection.py
  tests/unit/test_yolo_detector_fake.py

SEMAINES 3-4 :
  src/fog_detector/domain/cooldown.py           ← anti-répétition
  src/fog_detector/domain/alert_event.py        ← construction du JSON conforme au schéma
  src/fog_detector/adapters/local_alarm.py      ← alarme console
  src/fog_detector/adapters/mqtt_publisher.py   ← MQTT QoS 1 + reconnexion auto
  src/fog_detector/config.py                    ← variables d'environnement
  src/fog_detector/application/process_frame.py ← pipeline principal
  tests/unit/test_cooldown.py
  tests/unit/test_alert_event_contract.py       ← validé contre le vrai schéma JSON
  tests/unit/test_process_frame.py
  tests/integration/test_mqtt_integration.py   ← avec Mosquitto dans Docker

SEMAINE 5 :
  src/fog_detector/main.py                      ← point d'entrée

SEMAINES 6-8 :
  src/fog_detector/adapters/sqlite_outbox.py   ← tampon hors ligne
  src/fog_detector/application/flush_outbox.py ← renvoyer les alertes en attente
  fog-detector/Dockerfile                       ← multi-architecture amd64 + arm64
  tests/unit/test_flush_outbox.py

SEMAINES 9-10 :
  src/fog_detector/metrics.py                  ← images/s, inference_ms, outbox_size
```

