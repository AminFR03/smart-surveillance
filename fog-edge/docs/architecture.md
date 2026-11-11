# Architecture Technique du Nœud Fog-Edge

## 1. Vue d'ensemble et Architecture Hexagonale

Le nœud **fog-edge** applique les principes des *Ports et Adaptateurs* (Architecture Hexagonale).
Le cœur de métier (**Domain**) et les cas d'utilisation (**Application**) sont écrits en Python pur 3.12 avec typage strict (`mypy --strict`), sans dépendance directe à OpenCV, Ultralytics, Paho MQTT ou SQLite.

```
       +-------------------------------------------------------+
       |                     ADAPTERS                          |
       |  [OpenCVSource]  [YoloTracker]   [YoloPoseEstimator]  |
       |         |               |                 |           |
       |         v               v                 v           |
       |  +-------------------------------------------------+  |
       |  |                    PORTS                        |  |
       |  |   VideoSource     Tracker       PoseEstimator   |  |
       |  +-------------------------------------------------+  |
       |         |               |                 |           |
       |         +---------------+-----------------+           |
       |                         |                             |
       |                         v                             |
       |  +-------------------------------------------------+  |
       |  |                 APPLICATION                     |  |
       |  |            ProcessFrameUseCase                  |  |
       |  |          RunPoseOnTriggerUseCase                |  |
       |  |             ExportClipUseCase                   |  |
       |  |          PublishBufferedUseCase                 |  |
       |  +-------------------------------------------------+  |
       |                         |                             |
       |                         v                             |
       |  +-------------------------------------------------+  |
       |  |                   DOMAIN                        |  |
       |  |   BBox, Track, Frame, Pose, KeyPoint            |  |
       |  |   Zone, point_in_polygon, bbox_overlaps_zone    |  |
       |  |   distance_ratio, center_speed                  |  |
       |  |   PoseFeatures, PoseFeatureTracker              |  |
       |  |   PoseTrigger, TriggerSession                   |  |
       |  |   CandidateEvent, RingBuffer                    |  |
       |  +-------------------------------------------------+  |
       |                         |                             |
       |         +---------------+-----------------+           |
       |         |               |                 |           |
       |  +-------------------------------------------------+  |
       |  |                    PORTS                        |  |
       |  | TrackPublisher CandidatePublisher ClipExporter    |  |
       |  |   LocalAlarm     MetricsCollector  OutboxStorage|  |
       |  +-------------------------------------------------+  |
       |         |               |                 |           |
       |         v               v                 v           |
       |  [MqttPublisher] [SqliteOutbox] [FfmpegClipExporter]  |
       |  [ConsoleAlarm]  [EdgeMetrics]  [GpioAlarm]           |
       |                     ADAPTERS                          |
       +-------------------------------------------------------+
```

---

## 2. Flux de Traitement d'une Image

1. **Acquisition** : `VideoSource` (OpenCV) capture une image à la cadence nominale (`FPS_LIMIT=5`).
2. **Détection & Suivi** : `Tracker` (YOLOv8n + ByteTrack) détecte les piétons et véhicules et leur affecte un `track_id` stable.
3. **Mise en tampon preuve** : L'image est compressée en JPEG et insérée dans le `RingBuffer` (10 secondes glissantes).
4. **Diffusion continue** : Les pistes sont publiées sur `surveillance/{site}/{camera_id}/tracks` (QoS 0).
5. **Déclencheur de pose** :
   - Si 2 personnes sont à proximité (`distance_ratio < 1.0`), ou si une personne est proche d'un véhicule en mouvement, une fenêtre d'observation de 3 secondes s'ouvre.
   - `PoseEstimator` extrait les 17 keypoints.
   - `PoseFeatureTracker` calcule la vitesse normalisée des poignets et l'orientation corporelle (détection de chute).
   - En fin de fenêtre, un `CandidateEvent` est émis en **QoS 1** vers `surveillance/{site}/{camera_id}/candidates`.
6. **Autonomie & Hors Ligne** :
   - En cas d'événement violent ou de chute, l'`Alarm` locale se déclenche immédiatement sans attendre le hub (< 2 s).
   - Si le broker MQTT est inaccessible, les événements candidats sont automatiquement sécurisés dans l'`outbox` SQLite locale et rejoués dès le retour de la connexion.
