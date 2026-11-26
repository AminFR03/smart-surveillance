# Smart Surveillance — Vidéosurveillance intelligente de parking (Fog & Cloud)

**Projet d'équipe (3 personnes) · ENIS, Génie Informatique · Nov. 2026 – Janv. 2027 (10 semaines)**
**Mon rôle : Développeur Backend & Software Craftsmanship (Personne 1)**

---

## Le projet en bref

Des caméras surveillent un parking. Au lieu d'envoyer toute la vidéo dans le cloud, des
**nœuds fog** analysent les images sur place avec l'IA (YOLOv8 + ByteTrack). Ils repèrent
les comportements suspects : **vol de voiture, rôdeur, intrusion en zone interdite, violence**.
Une alarme locale se déclenche tout de suite. Ensuite, seules les **alertes vérifiées**
(score, images clés, lieu, heure) partent vers le cloud, où elles sont stockées et affichées
dans un tableau de bord web.

**Avantages :** réaction rapide, peu de bande passante, vidéos qui restent sur place
(vie privée), et détection qui continue **même sans internet**.

```
cam-01 → [fog-edge 1] ┐
cam-02 → [fog-edge 2] ┼─ MQTT local ─→ [fog-hub] ─── MQTT ───→ [Cloud]
cam-03 → [fog-edge 3] ┘                  │ règles, score,        API FastAPI, PostgreSQL,
         YOLOv8 + ByteTrack              │ corrélation,          MinIO, dashboard React,
                                         │ outbox hors ligne     ArgoCD, Prometheus/Grafana
                                         ↓
                                  sirène / écran local
```

---

## Ce que j'ai réalisé

### 1. Fog-hub : moteur de règles et de corrélation (Python)
- Moteur de **règles métier** : rôdeur autour des voitures, intrusion en zone interdite,
  vol de véhicule, violence (bagarre, personne au sol).
- **Score de gravité de 0 à 100** et classement en 3 niveaux (info, suspecte, critique),
  avec des bonus (nuit, plusieurs caméras).
- **Corrélation multi-caméras** : une même scène vue par plusieurs caméras donne une seule alerte.
- **Outbox SQLite** : si internet est coupé, les alertes attendent en local et repartent
  dans l'ordre au retour du réseau, sans perte et avec leur heure d'origine.
- Sirène locale et récupération des clips vidéo auprès des nœuds edge.

### 2. API cloud `alerts-api` (FastAPI, architecture hexagonale)
- Réception des alertes par **MQTT (QoS 1)** et par HTTP, avec validation contre un schéma JSON.
- **Ingestion idempotente** : un même `event_id` reçu deux fois n'est enregistré qu'une fois
  (doublons MQTT et rejeu de l'outbox sans risque).
- Stockage des métadonnées dans **PostgreSQL** (migrations Alembic) et des images dans
  **MinIO / S3** (liens signés de courte durée).
- API REST : liste filtrable et paginée (gravité, type, caméra, zone, score, dates), détail,
  images ; sondes Kubernetes `/health` et `/health/ready` ; métriques **Prometheus** `/metrics`.

### 3. Tableau de bord web (React + TypeScript)
- Tableau des alertes avec **filtres**, compteurs par gravité, pagination et
  rafraîchissement automatique.
- Fiche détaillée : images clés, score, raisons de l'alerte, caméras concernées,
  délai fog → cloud (et mention « rejouée après une coupure réseau »).
- **Mur de caméras en direct**, qui met en évidence les caméras de l'alerte sélectionnée.
- Image Docker servie par **nginx**.

### 4. Qualité du code et travail d'équipe
- **TDD** (tests écrits avant le code) et **architecture hexagonale** (ports & adaptateurs)
  sur l'API et le fog-hub : la logique métier ne dépend d'aucune bibliothèque externe.
- **Plus de 250 tests automatisés** : 150 sur l'API (unitaires + contrat), 52 sur le fog-hub,
  52 sur le dashboard ; plus des tests d'intégration avec **Testcontainers**
  (PostgreSQL, MinIO, Mosquitto).
- **Contrats d'interface** partagés entre les 3 pistes (JSON Schema, OpenAPI, topics MQTT),
  vérifiés automatiquement par des tests de contrat.
- Règles d'équipe écrites et appliquées : `CONTRIBUTING.md`, modèle de Pull Request,
  **Conventional Commits**, hooks **pre-commit** (ruff, black, mypy strict, detect-secrets),
  **SonarQube**, relecture de code croisée (aucune fusion sans approbation).
- Décisions d'architecture documentées en **ADR**.

---

## Technologies

| Domaine | Outils |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic, SQLAlchemy, Alembic |
| Données | PostgreSQL, MinIO (S3), SQLite |
| Messagerie / IoT | MQTT (Mosquitto, paho-mqtt) |
| Frontend | React, TypeScript, Vite, nginx |
| IA / Vision (équipe) | YOLOv8, ByteTrack, OpenCV |
| Tests & qualité | pytest, Vitest, Testing Library, Testcontainers, SonarQube, ruff, black, mypy |
| DevOps (équipe) | Docker, Kubernetes / K3s, Helm, ArgoCD (GitOps), GitHub Actions, Terraform, Prometheus, Grafana |

---

## Compétences mises en avant

Architecture hexagonale · TDD · Conception d'API REST · Systèmes distribués Fog/Cloud ·
Messagerie MQTT et idempotence · Tolérance aux pannes réseau · Tests d'intégration ·
Revue de code · Travail en équipe avec Git et Pull Requests

---

## Version courte (à copier dans le CV)

**Smart Surveillance — Vidéosurveillance intelligente Fog & Cloud** · *Projet d'équipe, ENIS, 2026*
- Conçu le moteur de règles du nœud fog (vol, intrusion, violence) avec score de gravité 0–100,
  corrélation multi-caméras et file d'attente hors ligne (SQLite) sans perte d'alertes.
- Développé une API FastAPI en architecture hexagonale : ingestion MQTT idempotente,
  PostgreSQL, MinIO, métriques Prometheus.
- Réalisé le tableau de bord React/TypeScript (filtres, détail des alertes, caméras en direct).
- Appliqué le TDD (250+ tests, Testcontainers), les contrats d'interface et la revue de code
  (pre-commit, SonarQube, Conventional Commits).

*Python · FastAPI · PostgreSQL · MQTT · React · TypeScript · Docker · Kubernetes · ArgoCD*
