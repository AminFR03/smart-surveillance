# Vidéosurveillance de parking – Plan d'implémentation v2

*Détection de vol et de violence · 3 nœuds fog edge (caméras) + 1 nœud fog hub + cloud · 10 semaines · 3 personnes*

Cette version garde l'ossature de ton plan actuel (monorepo, contrats figés en semaine 1, outbox, GitOps, cercle de relecture) et change le cœur : on passe de « détecter des objets » à « **détecter des comportements suspects** » grâce au tracking, aux zones, à un moteur de règles et à un score de gravité.

## 1. Objectif et périmètre

**But** : sur un parking, repérer en quelques secondes (a) des comportements de **vol** (rôdeur autour des voitures, intrusion dans un véhicule, vol de voiture) et (b) de la **violence** (bagarre entre personnes, personne renversée ou agressée près d'une voiture), alerter sur place même sans internet, et centraliser les preuves dans le cloud.

**Dans le périmètre (jusqu'au gel, fin de semaine 9)** :

- 4 types d'événements : `loitering` (rôdeur), `intrusion` (zone interdite / véhicule), `violence`, `vehicle_theft`.
- 3 niveaux de gravité : `info`, `suspect`, `critical`.
- Preuve : images clés immédiatement, clip vidéo envoyé ensuite.
- Fonctionnement hors ligne complet (détection, règles, alarme locale, outbox).
- Déploiement GitOps et monitoring.

**Hors périmètre** : reconnaissance faciale, lecture de plaques, modèle vidéo entraîné (bonus seulement si tout est fini), application mobile.

**Honnêteté du résultat** : le système détecte des *comportements suspects*, jamais une certitude de vol. Un humain valide l'alerte. À écrire tel quel dans le rapport.

## 2. Architecture

```
  cam-01 ─▶ [fog-edge 1] ─┐
  cam-02 ─▶ [fog-edge 2] ─┼─ MQTT local ─▶ [fog-hub] ──▶ MQTT/HTTP ──▶ [Cloud]
  cam-03 ─▶ [fog-edge 3] ─┘   (Mosquitto       │  règles, score,            API, PostgreSQL,
                              sur le hub)      │  corrélation, clips,       MinIO, dashboard,
                                               │  alarme parking, outbox    ArgoCD, Grafana
                                               ▼
                                        sirène / écran local
```

| Composant | Rôle | Reste vrai sans internet ? |
| --- | --- | --- |
| **fog-edge** (×3) | Lit la caméra, YOLOv8n + tracking (ByteTrack), tampon vidéo circulaire de 10 s, pose (YOLOv8n-pose) **uniquement sur déclenchement**, envoie pistes et événements candidats au hub | Oui (tampon local, reconnexion au hub) |
| **fog-hub** (×1) | Courtier Mosquitto local, corrélation des 3 caméras, moteur de règles, score de gravité, alarme du parking, montage des clips, outbox SQLite vers le cloud | Oui (alarme locale, outbox) |
| **cloud** | Reçoit les alertes, stocke métadonnées (PostgreSQL) et preuves (MinIO), dashboard, monitoring | Non nécessaire pour détecter |

**Règle d'or conservée** : ni l'edge ni le hub ne dépendent du cloud pour détecter et alerter localement.

**Matériel à confirmer au benchmark de la semaine 1** : l'hypothèse de travail est edge = Raspberry Pi 5 ou mini-PC, hub = mini-PC plus puissant. Si la pose est trop lente sur l'edge, repli : l'edge envoie une rafale de 3 s de recadrages au hub qui exécute la pose (voir risques).

## 3. Qui fait quoi

Pour équilibrer la charge, le moteur de règles (logique pure, idéal pour le TDD) va à P1, et la vision à P2.

|  | **P1 – Dev / Craftsmanship** | **P2 – Fog edge / IA** | **P3 – Cloud / DevOps** |
| --- | --- | --- | --- |
| En une phrase | API cloud, dashboard, **cerveau du hub** (règles, score), qualité | Vision sur les caméras : détection, tracking, pose, tampon vidéo, jeu de scénarios | Infrastructure, K3s, GitOps, monitoring, courtier MQTT |
| Dossiers | `cloud-api/`, `dashboard/`, `fog-hub/`, `contracts/`, `CONTRIBUTING.md`, `.pre-commit-config.yaml`, `sonar-project.properties` | `fog-edge/`, `eval/` (vidéos, annotations, mesures) | `deploy/`, `.github/workflows/`, `docker-compose.yml`, `Makefile`, `README.md`, `docs/runbook.md` |
| Technologies | Python, FastAPI, PostgreSQL, MinIO, React, pytest, SonarQube | YOLOv8n / pose, ByteTrack, OpenCV, paho-mqtt, SQLite, Docker multi-arch | Docker, K3s, Helm, ArgoCD, Terraform, GitHub Actions, Prometheus, Grafana |
| Relit le code de | P2 | P3 | P1 |

Le cercle de relecture reste P1 → P2 → P3 → P1, sous 24 h, PR de moins de 400 lignes, aucun push direct sur `main`, commits `test:` avant `feat:`.

## 4. Arborescence du dépôt (changements par rapport à v1)

```
smart-surveillance/
├── contracts/        # PARTAGÉ : 3 approbations
│   ├── alert-event.schema.json   # v2 : événement final hub → cloud
│   ├── track-event.schema.json   # NOUVEAU : edge → hub (pistes, candidats)
│   ├── zones.schema.json         # NOUVEAU : format des zones et horaires
│   ├── openapi.yaml
│   └── mqtt-topics.md
├── cloud-api/        # P1 (+ filtres event_type / severity, clips)
├── dashboard/        # P1 (+ lecteur de clip, carte des zones)
├── fog-hub/          # P1 : hexagonal
│   └── src/fog_hub/
│       ├── domain/   # track_state.py, rules/ (loitering, intrusion,
│       │             #   violence, theft), scoring.py, correlation.py, ports.py
│       ├── application/  # evaluate_tracks.py, raise_alert.py, build_clip.py,
│       │                 # flush_outbox.py
│       └── adapters/     # mqtt_subscriber.py, mqtt_cloud_publisher.py,
│                         # sqlite_outbox.py, clip_store.py, siren.py
├── fog-edge/         # P2 : hexagonal (remplace fog-detector/)
│   └── src/fog_edge/
│       ├── domain/   # detection.py, track.py, zones.py, ring_buffer.py,
│       │             # candidate_event.py, ports.py
│       ├── application/  # process_frame.py, run_pose_on_trigger.py,
│       │                 # export_keyframes.py
│       └── adapters/     # opencv_source.py, yolo_detector.py, bytetrack_tracker.py,
│                         # pose_detector.py, mqtt_publisher.py, local_alarm.py
├── eval/             # P2 : videos/, annotations/, run_eval.py, rapport
├── deploy/helm/      # alerts-api, dashboard, platform, fog-edge, fog-hub
└── docs/             # + zones-calibration.md, rules.md
```

## 5. Contrats à figer en semaine 1

### 5.1 MQTT

| Élément | Valeur |
| --- | --- |
| Pistes (edge → hub) | `surveillance/{site}/{camera_id}/tracks` : QoS 0, \~5 messages/s, léger |
| Candidats (edge → hub) | `surveillance/{site}/{camera_id}/candidates` : QoS 1 (ex. 2 personnes proches, pose suspecte) |
| Demande de clip (hub → edge) | `surveillance/{site}/{camera_id}/clip-request` : QoS 1 |
| Alertes (hub → cloud) | `surveillance/{site}/hub/alerts` : QoS 1, non retained |
| Statut | `surveillance/{site}/{node}/status` : retained, « offline » en last will, pour les 4 nœuds |
| Courtiers | Mosquitto **local sur le hub** (les edges s'y connectent) ; Mosquitto cloud pour hub → cloud |

Point important : le courtier est sur le hub, donc l'edge et le hub continuent de communiquer quand internet est coupé.

### 5.2 Événement de piste (edge → hub)

```json
{
  "schema_version": 1,
  "camera_id": "cam-01",
  "frame_ts": "2026-11-20T22:14:03.200Z",
  "tracks": [
    {"track_id": 12, "label": "person", "bbox": [120, 80, 340, 460], "confidence": 0.87},
    {"track_id": 3,  "label": "car",    "bbox": [400, 200, 900, 480], "confidence": 0.93}
  ]
}
```

### 5.3 Événement d'alerte (hub → cloud), schema\_version 2

```json
{
  "schema_version": 2,
  "event_id": "7b0f6f0e-5f5b-4f0e-9a3e-1c2d3e4f5a6b",
  "site": "parking-nord",
  "hub_node": "hub-1",
  "event_type": "loitering | intrusion | violence | vehicle_theft",
  "severity": "info | suspect | critical",
  "score": 75,
  "reasons": ["loitering_near_car", "night", "multi_camera"],
  "cameras": ["cam-01", "cam-02"],
  "track_ids": [12, 15],
  "zone": "zone-b",
  "detected_at": "2026-11-20T22:14:03Z",
  "keyframes_jpeg_base64": ["<JPEG, 640 px max, < 150 Ko>"],
  "clip_available": false
}
```

- `detected_at` est l'heure du nœud fog (UTC) : une alerte rejouée garde sa vraie heure.
- 1 à 3 images clés (base64) partent tout de suite ; le **clip** suit après (5.4), pour ne jamais alourdir MQTT ni retarder l'alerte.
- `event_id` sert à ignorer les doublons (livraison « au moins une fois »).
- `reasons` est une liste de codes fixes, documentée dans `docs/rules.md`, utile pour expliquer chaque alerte dans le dashboard.

### 5.4 API REST (ajouts à v1)

| Méthode et chemin | Rôle |
| --- | --- |
| `GET /alerts` | + filtres `event_type`, `severity`, `zone`, `min_score` |
| `PUT /alerts/{id}/clip` | Le hub envoie le clip MP4 (H.264, 20 s, < 10 Mo) une fois l'alerte acceptée ; idempotent |
| `GET /alerts/{id}/clip` | Redirection vers un lien MinIO de courte durée |
| `PATCH /alerts/{id}/review` | Un opérateur marque l'alerte « confirmée » ou « fausse alerte » (sert à mesurer la précision) |

### 5.5 Zones et horaires (`contracts/zones.schema.json`)

Un fichier YAML par caméra : polygones en pixels (`parking_spots`, `restricted`, `entrance`), plus horaires de nuit par site (ex. 21 h – 6 h). Pas de calibration métrique : on travaille en pixels et en zones, ce qui suffit pour la démo.

### 5.6 Conventions inchangées

Python 3.12, ruff + black + mypy, Node 20, Conventional Commits, dates ISO 8601 UTC, clés JSON en snake\_case, configuration par variables d'environnement, images `ghcr.io/<org>/<composant>:<sha>`, jamais de `latest`.

## 6. Règles de détection (spécification de départ)

Tous les seuils sont **configurables** et réglés en semaine 8 avec le jeu d'évaluation. Valeurs de départ :

### 6.1 Vol

| Règle | Condition (par piste) | Points |
| --- | --- | --- |
| Rôdeur près d'une voiture | Personne dont la boîte recoupe la zone élargie (+30 %) d'une voiture, présente plus de 20 s | +20 |
| Tour de véhicules | Même personne proche d'au moins 3 voitures différentes en 5 min | +25 |
| Zone interdite | Personne dans une zone `restricted` | +30 |
| Intrusion véhicule | Personne qui reste collée à une voiture à l'arrêt plus de 10 s, hors horaires normaux | +30 |
| Vol de voiture | Voiture immobile depuis plus de 5 min qui démarre vite, avec une personne disparue dans sa zone juste avant | +60 |
| Nuit | Événement pendant les horaires de nuit | +15 |
| Continuité multi-caméras | Une personne passe de cam-01 à cam-02 (puis cam-03) en moins de 60 s, ré-identification par position, temps et couleur dominante, **sans visage** | +15 |

### 6.2 Violence

| Règle | Condition | Points |
| --- | --- | --- |
| Bagarre | 2 personnes ou plus à moins d'une largeur de boîte l'une de l'autre, avec vitesse des poignets élevée sur au moins 1,5 s (pose) | +50 |
| Personne au sol | Une personne passe de debout à allongée, avec une autre debout à côté plus de 3 s | +30 |
| Choc personne / voiture | Personne et véhicule en mouvement dont les boîtes se recoupent, suivi d'une chute de la personne | +40 |

### 6.3 Score de gravité

On additionne les points actifs pour un même groupe de pistes, plafonné à 100.

| Score | Gravité | Action |
| --- | --- | --- |
| moins de 30 | `info` | Journalisé, visible dans le dashboard, pas d'alarme |
| 30 à 59 | `suspect` | Alerte dashboard, notification, pas de sirène |
| 60 et plus | `critical` | Sirène locale, notification immédiate, clip prioritaire |

**Anti-spam** : au plus une alerte par groupe de pistes, par type et par intervalle (cooldown). Une alerte déjà envoyée peut être **mise à jour** (le score monte) avec le même `event_id`.

### 6.4 Déclenchement en cascade (économie de CPU)

1. Détection + tracking en continu, à 5 images/s environ, sur chaque edge.
2. La **pose** ne tourne que si deux personnes sont proches ou si une personne est près d'un véhicule en mouvement, pendant une fenêtre de 3 s.
3. Le **hub** ne fait que de la logique légère sur les pistes, il n'analyse pas de vidéo en continu.
4. *Bonus final* : classifieur vidéo (type RWF-2000) lancé uniquement sur les candidats de violence, pour confirmer.

### 6.5 Preuve vidéo

Chaque edge garde un tampon circulaire de 10 s en mémoire. Quand le hub confirme une alerte, il envoie `clip-request` ; l'edge exporte 10 s avant et 10 s après, le hub stocke le clip sur disque, puis le pousse via `PUT /alerts/{id}/clip` (la file d'attente de l'outbox gère les coupures). Si le floutage des visages est faisable (détecteur léger de visages, sinon flou sur le haut des boîtes de personnes), il s'applique **avant** l'envoi au cloud.

## 7. Tâches par personne

### P1 – Dev / Craftsmanship

**Semaines 1–2 : fondations et contrats**

- Dépôt, `CONTRIBUTING.md`, modèle de PR, pre-commit (ruff, black, mypy, detect-secrets), avec P3 pour la protection de `main`.
- Écrire avec P2 et P3 les contrats v2 : `alert-event.schema.json`, `track-event.schema.json`, `zones.schema.json`, `openapi.yaml`, `mqtt-topics.md`.
- Squelette `cloud-api/` avec `/health` et un premier test qui échoue ; entité `Alert` (type, gravité, score, raisons) avec tests d'abord.
- Squelette `fog-hub/` : `domain/track_state.py`, `ports.py`.

**Semaines 3–4 : API et premières règles**

- `ingest_alert`, `POST /alerts`, `GET /alerts` avec filtres, adaptateur PostgreSQL, migration Alembic, adaptateur MinIO, route photo.
- Hub, TDD pur : règle `loitering` (rôdeur), règle `intrusion` (zone interdite), `scoring.py`, cooldown. Tests avec des pistes fabriquées à la main, sans vidéo.
- Tests de contrat : événements du hub validés contre le schéma.

**Semaine 5 : première alerte de bout en bout**

- Abonné MQTT du hub (`mqtt_subscriber.py`), publication vers le cloud, doublons ignorés côté API.
- Pair-programming : vidéo → edge → hub → cloud → base + MinIO.

**Semaines 6–8 : règles avancées, qualité, dashboard**

- Règles `violence` (consomme les candidats de pose de l'edge), `vehicle_theft`, tour de véhicules, corrélation multi-caméras.
- Hub : `build_clip.py`, `clip_store.py`, outbox SQLite avec ordre conservé, `PUT /alerts/{id}/clip`.
- SonarQube vert, couverture de 80 % sur `domain/` et `application/` (API **et** hub).
- Dashboard : tableau d'alertes avec filtres type / gravité / zone, pastille de gravité, lecteur de clip, détail des `reasons`, bouton « confirmer / fausse alerte ».

**Semaines 9–10 : fiabilité et rendu**

- Test de charge de l'ingestion ; refactoring issu des revues ; `/metrics` (`alerts_received_total`, `alerts_by_type`, `alerts_duplicate_total`, `ingest_seconds`).
- `docs/architecture.md`, `docs/rules.md`, ADR ; rapport de couverture et Sonar.

### P2 – Fog edge / IA

**Semaines 1–2 : la détection tourne**

- Installer Ultralytics, lancer YOLOv8n sur une vidéo ; `benchmark_fps.py` (détection seule, détection + tracking, pose) sur la **vraie machine cible edge** ; poster le résultat. **Décision de la semaine 1** : où tourne la pose.
- Constituer `eval/videos/` : au moins 8 scénarios courts (rôdeur, bagarre jouée, personne au sol, voiture qui part, passage normal, nuit, pluie, groupe qui marche). Annoter à la main le début et la fin de chaque événement attendu (CSV).
- Valider les contrats avec P1 et P3.

**Semaines 3–4 : de l'image aux pistes**

- Squelette hexagonal ; `opencv_source.py` (fichier d'abord), `yolo_detector.py`, `bytetrack_tracker.py` (identifiants persistants), tests avec faux détecteur.
- `domain/zones.py` : chargement des polygones, test d'inclusion.
- `mqtt_publisher.py` : pistes en QoS 0 vers le hub, statut `offline` en last will, reconnexion automatique.
- Métriques : images/s, temps d'inférence, nombre de pistes actives.

**Semaine 5 : première alerte de bout en bout**

- Lancer les 3 edges (ou 1 réel + 2 vidéos) vers le hub ; vérifier avec P1 que la règle rôdeur se déclenche sur une vidéo.

**Semaines 6–8 : pose, tampon vidéo, matériel**

- `pose_detector.py` (YOLOv8n-pose), `run_pose_on_trigger.py` : déclenchement sur proximité, publication de `candidates` (vitesse des poignets, personne au sol).
- `ring_buffer.py` et `export_keyframes.py` : tampon de 10 s, export de clips sur `clip-request`.
- Sources webcam et RTSP ; alarme locale sur l'edge (console, puis buzzer GPIO ou écran).
- Image Docker multi-architecture ; test sur de vrais nœuds K3s avec P3 ; **tampon des pistes si le hub est injoignable** (rejeu de rafales courtes, pas de perte de candidats critiques).

**Semaines 8–9 : mesure et réglage**

- `eval/run_eval.py` : rejoue les vidéos annotées dans toute la chaîne et calcule **rappel, précision, délai de détection, fausses alertes par heure**.
- Réglage des seuils avec P1 ; test à 3 caméras en parallèle ; test avec coupure de 10 minutes.

**Semaine 10**

- Rapport : benchmark, choix des modèles, tableau des résultats de `eval/`, limites connues ; vidéos de secours pour la démo.

### P3 – Cloud / DevOps

**Semaines 1–2 : base locale et CI**

- Créer le dépôt, protection de `main`, `CODEOWNERS`.
- `docker-compose.yml` : Mosquitto (cloud), PostgreSQL, MinIO ; **second Mosquitto « hub » pour simuler le courtier local** ; `.env.example` ; `Makefile` (`up`, `test`, `lint`, `build`, `kind-up`).
- Cluster Kind ; workflows `ci-cloud-api.yml`, `ci-fog-edge.yml`, `ci-fog-hub.yml`, `ci-dashboard.yml` ; Dockerfiles avec P1 et P2.
- Apprendre K3s (VM ou Raspberry Pi).

**Semaines 3–4 : plateforme**

- Chart `platform/` (Mosquitto, PostgreSQL, MinIO) sur Kind ; images sur GHCR (tag = SHA).
- ArgoCD sur Kind ; squelette Terraform (réseau, cluster, stockage) ; `ci-deploy-lint.yml`.
- **Bridge MQTT** ou configuration cloud pour que le hub publie vers le cloud avec reconnexion automatique.

**Semaine 5 : première alerte**

- Toute la pile cloud avec `docker compose up` ; pair-programming.

**Semaines 6–7 : GitOps sur 4 nœuds**

- `release-images.yml` (build, push, mise à jour du tag dans `deploy/environments/prod/values-*.yaml`) ; Terraform du cloud.
- App-of-apps ArgoCD ; `deploy/k3s/install-fog-node.sh` avec deux rôles : label `role=fog-edge` (×3, avec `camera_id` en variable) et `role=fog-hub` (×1) ; charts `fog-edge` (DaemonSet ou 3 releases) et `fog-hub` (Deployment, volume persistant pour l'outbox et les clips).
- Premier déploiement GitOps sur les edges et le hub.

**Semaines 8–9 : monitoring et pannes**

- kube-prometheus-stack, ServiceMonitors (API, hub, edges).
- Tableau Grafana : état des 4 nœuds, alertes par minute **et par type/gravité**, images/s par caméra, `outbox_size`, latence edge → hub.
- Règles d'alerte : nœud arrêté, caméra sans image depuis 30 s, outbox qui grossit, erreurs 5xx.
- Tests de panne : tuer un pod edge, couper le réseau du hub, redémarrer le hub, déconnecter une caméra ; noter les résultats.

**Semaine 10**

- Runbook, schéma d'infrastructure, `README.md` final, environnement de démo gelé.

## 8. Planning des 10 semaines

| Sem. | P1 : Dev / Craftsmanship | P2 : Fog edge / IA | P3 : Cloud / DevOps | Jalon (tous) |
| --- | --- | --- | --- | --- |
| 1 | Dépôt, règles de branche, contrats v2 ; squelette API | YOLOv8n + benchmark, début du jeu de scénarios | Compose (2 courtiers), Kind, squelette de CI | Les 3 contrats fusionnés ; décision sur la pose |
| 2 | Entité `Alert`, ports, `ingest_alert` (TDD) ; squelette hub | Squelette edge, source OpenCV, YOLO, tracking | Dockerfiles, CI lint + tests | `make up` démarre la pile |
| 3 | `POST/GET /alerts`, PostgreSQL ; règles rôdeur et zone interdite | Zones, pistes publiées, statut MQTT | Helm platform, images GHCR | Pistes de l'edge acceptées par les tests de contrat du hub |
| 4 | MinIO, route photo ; score, cooldown ; couverture 80 % | Métriques, reconnexion, 3 flux simultanés | ArgoCD sur Kind, Terraform, bridge MQTT | Edge → hub → courtier cloud fonctionnent |
| 5 | Abonné hub, publication cloud, doublons | Edges lancés vers le hub | Cloud complet dans Compose ; pair-programming | **Première alerte : vidéo → hub → base + photo MinIO** |
| 6 | Règles violence et vol de voiture ; filtres de liste ; squelette dashboard | Pose sur déclenchement, candidats | `release-images.yml`, Terraform | Une bagarre jouée génère une alerte `critical` |
| 7 | Dashboard (tableau, filtres, gravité) ; corrélation multi-caméras | Tampon vidéo, export de clips ; image multi-arch ; test K3s | App-of-apps, nœuds edge + hub joints ; pair-programming | `git push` déploie cloud, hub et edges |
| 8 | Clips (hub, API, lecteur) ; outbox hub ; Sonar vert | Test hors ligne réel, alarme physique, premiers résultats `eval/` | Prometheus et Grafana, ServiceMonitors | Scènes 1 à 3 répétées |
| 9 | Test de charge, refactoring ; revue du gel | Réglage des seuils sur `eval/` ; test 3 caméras ; coupure 10 min | Tableau Grafana, règles d'alerte, tests de panne, runbook | **Gel des fonctionnalités**, tests de panne réussis |
| 10 | Architecture, rapport de couverture et Sonar | Résultats d'évaluation et limites pour le rapport ; vidéos de secours | Schéma d'infra, runbook final, démo gelée | Deux répétitions complètes, rapport, soutenance |

**Ordre de priorité si le temps manque** (couper depuis le bas) :

1. Tracking, zones, rôdeur, score, alerte de bout en bout (semaine 5).
2. Fonctionnement hors ligne et GitOps.
3. Pose et règles de violence.
4. Clips vidéo.
5. Vol de voiture, ré-identification multi-caméras.
6. Floutage des visages, classifieur vidéo (bonus).

## 9. Tests et évaluation

| Niveau | Quoi | Outil |
| --- | --- | --- |
| Unitaire | Règles et score avec pistes fabriquées (aucune vidéo) ; zones ; cooldown ; tampon | pytest, adaptateurs en mémoire |
| Contrat | Pistes, candidats et alertes validés contre les schémas dans les CI de **chaque** composant | jsonschema |
| Intégration | Edge ↔ Mosquitto ↔ hub ↔ API avec testcontainers | pytest + testcontainers |
| Évaluation | Vidéos annotées rejouées dans toute la chaîne : rappel, précision, délai, fausses alertes par heure | `eval/run_eval.py` |
| Panne | Coupure réseau, pod tué, caméra débranchée, redémarrage du hub | Scénarios manuels notés dans le runbook |

**Objectifs mesurables** (à confirmer après le benchmark) :

- Moins de 2 s entre l'événement filmé et l'alarme locale.
- 5 images/s tenues par edge, 3 caméras en parallèle.
- Rappel d'au moins 80 % sur les scénarios joués ; moins de 5 fausses alertes `suspect` ou `critical` par heure sur les vidéos de passage normal.
- Aucune alerte perdue après 10 min sans internet ; aucun doublon après reconnexion.

## 10. Scènes de démo (5, répétées deux fois en semaine 10)

| Scène | Ce qu'on montre | Doit être vrai | Responsable |
| --- | --- | --- | --- |
| 1. Rôdeur | Quelqu'un tourne autour de deux voitures : alerte `suspect` avec images clés et raisons | Alerte au dashboard en moins de 5 s ; raisons lisibles | P2 + P1 |
| 2. Bagarre | Scène jouée : alerte `critical`, sirène locale, clip disponible | Alarme locale en moins de 2 s ; clip lisible dans le dashboard | P2 + P1 |
| 3. Coupure | On coupe internet : l'alarme locale part toujours, `outbox_size` monte | Pas de plantage ; compteur visible dans Grafana | P1 (hub) + P2 |
| 4. Reconnexion et GitOps | Retour du réseau : alertes en attente avec leur `detected_at` d'origine. Puis un changement de libellé du dashboard, `git push`, ArgoCD déploie | Aucun doublon ; CI verte ; synchronisation en quelques minutes | P3 + P1 |
| 5. Monitoring et fiabilité | Grafana : 4 nœuds, alertes par type, images/s ; on tue un pod edge et il revient | Dashboard JSON versionné et chargé automatiquement | P3 |

Garder un enregistrement vidéo de chaque scène et `docs/demo-script.md` avec les commandes exactes.

## 11. Risques et solutions de repli

| Risque | Premier signe | Solution de repli |
| --- | --- | --- |
| Pose trop lente sur l'edge | Moins de 3 images/s en pose au benchmark | Pose uniquement sur déclenchement, entrée de 320 px, ou envoi de recadrages au hub qui exécute la pose |
| Trop de fausses alertes | Plus de 5 par heure sur vidéos de passage normal | Seuils par zone, plus de poids à la nuit et aux zones interdites, délai d'observation plus long avant `suspect` |
| Scènes de violence difficiles à jouer ou à filmer | Peu de scénarios exploitables en semaine 3 | Vidéos publiques de bagarres et de chutes pour `eval/`, scénarios joués avec des figurants, pose réutilisée sur ces séquences |
| Perte d'identité des pistes (occultations) | Un même passant change de `track_id` | Fenêtre de ré-association par position et temps ; règles tolérantes au changement d'identifiant |
| Kubernetes difficile | Charts non fonctionnels sur Kind en semaine 2 | Compose reste le chemin de démo ; K3s et ArgoCD terminés en semaines 6–7 avec aide en pair-programming |
| Dérive des contrats | Événements rejetés à l'intégration | Tests de contrat dans les CI de chaque composant dès la semaine 3 |
| P1 surchargé (API + hub + dashboard) | Retard cumulé en semaine 4 | P2 reprend les adaptateurs du hub (clip, sirène) ; clips repoussés avant le règles de base |
| Questions légales (RGPD) | Question à la soutenance | Aucun visage ni plaque stockés ; floutage avant envoi si possible ; durée de conservation définie dans l'ADR ; affichage de signalisation sur le parking |

## 12. Premières actions cette semaine

1. **Tous** : choisir P1, P2, P3 ; fixer les créneaux de réunion ; créer les 10 jalons.
2. **P3** : créer le dépôt GitHub, protection de branche, `CODEOWNERS`, premier `docker-compose.yml` avec les deux courtiers.
3. **P1** : pousser `CONTRIBUTING.md`, le modèle de PR et la première version des contrats v2 (5.2 à 5.5 de ce document) ; ouvrir la PR pour validation.
4. **P2** : lancer YOLOv8n sur une vidéo, mesurer images/s avec et sans tracking sur la machine edge cible, noter la décision sur la pose ; commencer la liste des scénarios de `eval/`.
5. **Tous** : écrire l'ADR 0001 (monorepo) et l'ADR 0002 (architecture fog à deux niveaux, courtier local sur le hub).

**Phrase clé pour la soutenance** : les caméras comprennent la scène sur place, le hub décide et alerte même sans internet, et le cloud centralise les preuves et automatise tout le déploiement ; le système signale des comportements suspects, c'est toujours un humain qui valide.
