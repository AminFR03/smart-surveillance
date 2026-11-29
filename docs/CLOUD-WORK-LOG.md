# Journal de travail Cloud / DevOps (P3) — Phase 4

Ce document explique, étape par étape et en langage simple, tout le travail réalisé sur la partie Cloud / DevOps de **smart-surveillance** pour la soutenance.

---

## 1. Vue d'ensemble

### Architecture complète (flux des alertes et pipeline GitOps)

```mermaid
flowchart LR
    subgraph Parking["Parking (PC1 / PC2 / PC3)"]
        FE["fog-edge<br/>(YOLOv8n + ByteTrack)"] -->|MQTT local| FH["fog-hub<br/>(règles + outbox SQLite)"]
        FH -->|Bridge Mosquitto<br/>TLS + auth :8883| CMQTT
    end

    subgraph Cloud["Cloud (VM Ubuntu 24.04 + K3s)"]
        CMQTT["Mosquitto Cloud"] --> API["alerts-api<br/>(FastAPI :8000)"]
        API --> PG["PostgreSQL"]
        API --> MINIO["MinIO (photos)"]
        DASH["Dashboard<br/>(nginx :8080)"] -->|/api/*| API
        PROM["Prometheus + Grafana"] -.->|/metrics| API
    end

    subgraph GitOps["CI/CD & GitOps"]
        DEV["git push main"] --> GHA["GitHub Actions<br/>(build multi-arch)"]
        GHA --> GHCR["GHCR<br/>ghcr.io/aminfr03/*"]
        GHA -->|PR / bump tag| GIT["deploy/environments/prod/"]
        GIT -->|sync auto| ARGO["ArgoCD"]
        ARGO -->|déploie| Cloud
    end
```

### Tableau d'avancement

| Étape | Titre | Statut | Branche / PR |
|---|---|---|---|
| 0 | Préparation du poste et audit | Fait | `main` |
| 1 | Réparer la pile Docker Compose | Fait | `fix/compose-dashboard` |
| 2 | Publication des images sur GHCR | À faire | — |
| 3 | Charts Helm fonctionnels sur Kind | À faire | — |
| 4 | Terraform réel (VM Azure + K3s) | À faire | — |
| 5 | ArgoCD sur la VM | À faire | — |
| 6 | URL publique (Traefik + sslip.io + HTTPS) | À faire | — |
| 7 | Liaison PC1 → Cloud (bridge Mosquitto TLS) | À faire | — |
| 8 | Monitoring Prometheus & Grafana | À faire | — |
| 9 | Tests de panne et documentation finale | À faire | — |
| 10 | Gel de la démo et répétitions | À faire | — |

---

## Étape 0 — Préparation du poste et audit

- **Objectif :** Vérifier que tous les outils DevOps sont installés sur le poste et auditer l'existant par rapport aux 15 bugs identifiés dans `docs/PLAN-CLOUD-DEVOPS.md`.
- **Ce que j'ai fait :**
  - Synchronisation de `main` avec `origin/main` (7 commits récupérés).
  - Vérification des outils CLI installés (`docker`, `kubectl`, `helm`, `terraform`, `kind`, `argocd`, `yq`, `kubeconform`).
  - Lecture de tous les fichiers d'architecture, contrats, Compose, Helm, ArgoCD, Terraform et workflows CI.
  - Confirmation que les 15 bugs listés dans le plan sont bien présents dans le dépôt, et repérage de l'URL réelle du dépôt (`https://github.com/AminFR03/smart-surveillance.git`, avec un tiret).
- **Résultat vérifié :**
  - Les 8 outils CLI (`docker`, `kubectl`, `helm`, `terraform`, `kind`, `argocd`, `yq`, `kubeconform`) sont tous présents dans le `PATH`.
  - Docker Desktop n'était pas démarré au moment de l'audit (`npipe:////./pipe/dockerDesktopLinuxEngine` introuvable).
- **Ce que je dois faire moi-même :**
  1. Ouvrir Docker Desktop avant de lancer `make up` ou `make kind-up`.

---

## Étape 1 — Réparer la pile Docker Compose

- **Objectif :** Corriger la configuration du service `dashboard` dans `docker-compose.yml` pour qu'il soit accessible sur `http://localhost:3000` et qu'il joigne correctement `alerts-api` en local.
- **Ce que j'ai fait :**
  - [`docker-compose.yml`](../docker-compose.yml) : passage du mapping de port de `3000:80` à `3000:8080`, car nginx écoute sur le port `8080` dans `dashboard/nginx.conf`.
  - [`docker-compose.yml`](../docker-compose.yml) : ajout de `environment: API_UPSTREAM: http://api:8000` sur le service `dashboard`, car par défaut `dashboard/Dockerfile` pointe vers `http://alerts-api:8000`, alors que le service s'appelle `api` dans Compose.
- **Bugs corrigés :**
  - **Bug #1** : Port `3000:80` au lieu de `3000:8080` (le navigateur recevait une erreur de connexion sur `:3000`).
  - **Bug #2** : `API_UPSTREAM` absent (nginx renvoyait une erreur 502 Bad Gateway sur `/api/*` faute de résoudre `alerts-api`).
- **Comment tester :**
  ```powershell
  cp .env.example .env
  docker compose config
  make up
  curl http://localhost:8000/health
  curl http://localhost:3000/healthz
  python cloud-api/scripts/demo_alerts.py
  ```
  Puis ouvrir `http://localhost:3000` dans le navigateur, faire `make down` puis `make up`, et vérifier que les alertes et photos sont toujours là (persistées dans PostgreSQL et MinIO).
- **Résultat vérifié :**
  - `docker compose config` : validé sans erreur de syntaxe (voir sortie ci-dessous lors de l'exécution).
  - *Non testé en exécution réelle dans cette session* : `make up` et `demo_alerts.py` nécessitent que Docker Desktop soit démarré sur le poste.
- **Concepts à connaître :**
  - **Port mapping (`3000:8080`)** : relie le port `3000` de la machine hôte au port `8080` à l'intérieur du conteneur nginx.
  - **DNS interne Docker Compose** : chaque service d'un même fichier Compose est joignable par son nom de service (ici `api` sur le port `8000`).
  - **Reverse proxy nginx (`envsubst`)** : au démarrage du conteneur `dashboard`, l'image officielle nginx remplace `${API_UPSTREAM}` dans `default.conf.template` par la variable d'environnement `API_UPSTREAM`.
- **Décisions et alternatives :**
  - On aurait pu renommer le service `api` en `alerts-api` dans `docker-compose.yml`, mais ajouter `API_UPSTREAM=http://api:8000` évite de casser les habitudes/commandes existantes et valide déjà le mécanisme de variable utilisé ensuite dans Kubernetes.
- **Ce que je dois faire moi-même :**
  1. Démarrer Docker Desktop.
  2. Copier `.env.example` en `.env` (si pas déjà fait) et lancer `make up`.
  3. Tester `curl http://localhost:8000/health`, `curl http://localhost:3000/healthz`, puis `python cloud-api/scripts/demo_alerts.py` et vérifier `http://localhost:3000`.
- **Problèmes rencontrés :**
  - Docker Desktop n'était pas lancé ; la validation statique (`docker compose config`) a été effectuée à la place.

### Questions probables du jury (Étape 1)

1. **Pourquoi le dashboard écoute-t-il sur le port 8080 et non sur le port 80 ?**
   - Pour des raisons de sécurité : un conteneur qui tourne en utilisateur non-root ne peut pas ouvrir de port privilégié (< 1024) comme le port 80, donc nginx écoute sur 8080.
2. **Comment le frontend React communique-t-il avec l'API sans connaître son IP à l'avance ?**
   - Le navigateur appelle `/api/...` sur le même hôte que le dashboard ; nginx joue le rôle de reverse proxy et transmet ces requêtes vers `${API_UPSTREAM}` (injecté au démarrage du conteneur).
3. **Comment garantissez-vous que les alertes ne disparaissent pas au redémarrage de Docker Compose ?**
   - Grâce aux volumes Docker nommés (`pg_data` pour PostgreSQL et `minio_data` pour MinIO) et à `STORAGE_BACKEND=external`.

---

## Glossaire

- **API_UPSTREAM** : Variable d'environnement indiquant à nginx l'URL interne du backend `alerts-api`.
- **ArgoCD** : Outil GitOps qui surveille un dépôt Git et synchronise automatiquement les manifestes Kubernetes sur le cluster.
- **cert-manager** : Contrôleur Kubernetes qui demande et renouvelle automatiquement des certificats HTTPS (ex. via Let's Encrypt).
- **cloud-init** : Outil exécuté au premier démarrage d'une VM Linux pour installer des paquets (ici K3s) automatiquement.
- **GHCR** : *GitHub Container Registry* (`ghcr.io`), le registre d'images Docker de GitHub.
- **GitOps** : Méthode où Git est la source unique de vérité : toute modification de l'infrastructure ou des versions passe par un commit Git.
- **Helm** : Gestionnaire de paquets pour Kubernetes permettant de paramétrer des déploiements via des templates et des fichiers `values.yaml`.
- **Ingress** : Objet Kubernetes exposant un service HTTP/HTTPS vers l'extérieur via un nom de domaine.
- **K3s** : Distribution Kubernetes légère (idéale pour une petite VM ou un nœud edge/fog).
- **Kind** : *Kubernetes in Docker*, permet de lancer un cluster Kubernetes local dans des conteneurs Docker pour tester.
- **Mosquitto bridge** : Mécanisme natif de Mosquitto permettant à un broker local de relayer des messages MQTT vers un broker distant (avec file d'attente hors ligne).
- **NSG** : *Network Security Group* (pare-feu Azure contrôlant les ports autorisés sur la VM).
- **PrometheusRule** : Ressource Kubernetes définissant des règles d'alerte évaluées par Prometheus.
- **QoS 1** : Niveau de qualité de service MQTT garantissant la livraison « au moins une fois » (avec acquittement).
- **ReadinessProbe** : Sonde Kubernetes vérifiant qu'un pod est prêt à recevoir du trafic (ici `/health/ready`).
- **ServiceMonitor** : Ressource Kubernetes indiquant à Prometheus quels services scraper sur `/metrics`.
- **sslip.io** : Service DNS gratuit qui résout `x.<IP>.sslip.io` directement vers `<IP>`, pratique pour tester des Ingress sans acheter de domaine.
- **Traefik** : Reverse proxy / contrôleur Ingress installé par défaut avec K3s.
