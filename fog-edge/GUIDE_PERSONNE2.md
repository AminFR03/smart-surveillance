# Guide Personne 2 — Fog Edge / IA

**Rôle** : Vision sur les 3 caméras edge (Raspberry Pi 5 ou PC) — Détection YOLOv8n, tracking ByteTrack, estimation de pose YOLOv8n-pose sur déclenchement (économie CPU), tampon vidéo circulaire de 10 s, outbox SQLite locale, alarme locale immédiate.

---

## 1. Périmètre de Personne 2 (Plan v2)

| Composant | Dossier | Rôle |
|-----------|---------|------|
| **fog-edge** | `fog-edge/` | Ingestion vidéo, tracking multi-objets, pose déclenchée sur proximité, publication MQTT (pistes & candidats) vers le hub local |
| **eval** | `eval/` | Scénarios de test annotés (CSV), vidéos de test, calcul de rappel / précision / fausses alertes (`run_eval.py`) |

---

## 2. Commandes rapides (PowerShell)

### Script interactif tout-en-un
À la racine du projet, lancez simplement :
```powershell
.\run.ps1
```
Ou double-cliquez sur `commandes.bat`.

### Commandes manuelles (dans `fog-edge/`)

```powershell
cd fog-edge

# 1. Activer l'environnement virtuel
.venv\Scripts\Activate.ps1

# 2. Lancer tous les tests unitaires et contrats
python -m pytest tests/unit/ tests/contract/ -v

# 3. Lancer le benchmark FPS matériel
python scripts/benchmark_fps.py

# 4. Lancer le nœud fog-edge avec votre webcam ou un fichier vidéo
python -m fog_edge.main --source file:../samples/person.mp4
```

---

## 3. Architecture hexagonale de `fog-edge/`

```
fog-edge/
├── src/fog_edge/
│   ├── domain/                  # Logique métier pure (sans dépendance externe lourde)
│   │   ├── detection.py         # BBox, Track, Frame, Pose, KeyPoint
│   │   ├── track.py             # Pistes actives et identifiants persistants
│   │   ├── zones.py             # Algorithme Ray-Casting d'inclusion dans les zones
│   │   ├── proximity.py         # Distance_ratio, vitesse, détection de rapprochement
│   │   ├── trigger.py           # Déclencheur de pose (CPU éco : fenêtre de 3 s)
│   │   ├── pose_features.py     # Vitesse des poignets, détection de personne au sol
│   │   ├── ring_buffer.py       # Tampon circulaire mémoire de 10 s (JPEG)
│   │   ├── candidate_event.py   # Événement candidat envoyé au hub (QoS 1)
│   │   └── ports.py             # Interfaces / Protocoles (ABC)
│   ├── application/             # Cas d'usage
│   │   ├── process_frame.py     # Pipeline image par image (détection + tracking + règles)
│   │   ├── run_pose_on_trigger.py # Exécution de la pose uniquement si déclenchée
│   │   ├── export_keyframes.py  # Extraction d'images clés (JPEG base64 < 150 Ko)
│   │   ├── export_clip.py       # Découpage et export du clip MP4 (10s avant + 10s après)
│   │   └── publish_buffered.py  # Vidage du tampon outbox lors de la reconnexion au hub
│   └── adapters/                # Implémentations concrètes
│       ├── opencv_source.py     # Lecture flux vidéo (fichier, webcam:0, RTSP)
│       ├── yolo_tracker.py      # Détecteur YOLOv8n + ByteTrack
│       ├── yolo_pose.py         # Estimateur de squelette YOLOv8n-pose
│       ├── mqtt_publisher.py    # Publication MQTT vers le hub (tracks QoS 0, candidats QoS 1)
│       ├── sqlite_buffer.py     # Outbox SQLite pour fonctionner 100% hors-ligne
│       ├── ffmpeg_clip_exporter.py # Export des clips MP4
│       └── local_alarm.py       # Alarme locale immédiate (sirène console / buzzer GPIO)
```

---

## 4. Déclenchement en cascade (Économie CPU)

1. **Détection + Tracking continu (~5 fps)** : YOLOv8n + ByteTrack tournent en continu. Très léger.
2. **Pose conditionnelle** : Le modèle `yolov8n-pose.pt` **ne tourne que si** :
   - Deux personnes sont en contact proche (`distance_ratio < 1.0` ou collision), OU
   - Une personne est proche d'un véhicule en mouvement.
   - Durée : fenêtre active de **3 secondes**, avec un temps de refroidissement (cooldown) pour éviter de recalculer inutilement.
3. **Le hub décide** : L'edge envoie les pistes et les candidats au hub, qui calcule le score de gravité final et décide de sonner l'alarme générale du parking ou de monter un clip vidéo.

---

## 5. Résumé des tests actuels

- **39 tests fog-edge réussis** (`tests/unit/` et `tests/contract/`).
- **16 tests fog-hub réussis** (`fog-hub/tests/`).
- Tout le domaine et les contrats sont testés et validés.

