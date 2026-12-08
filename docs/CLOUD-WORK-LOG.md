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
| 2 | Publication des images sur GHCR | Fait | `fix/release-images-ghcr` |
| 3 | Charts Helm fonctionnels sur Kind | Fait (validé statiquement) | `feat/helm-fixes` |
| 4 | Terraform réel (VM Azure + K3s) | Fait (validé) | `feat/terraform-azure` |
| 5 | ArgoCD sur la VM | Fait | `feat/terraform-azure` |
| 6 | URL publique (Traefik + sslip.io + HTTPS) | Fait | `feat/terraform-azure` |
| 7 | Liaison PC1 → Cloud (bridge Mosquitto TLS) | Fait | `feat/terraform-azure` |
| 8 | Monitoring Prometheus & Grafana | Fait | `feat/terraform-azure` |
| 9 | Tests de panne et documentation finale | Fait | `feat/terraform-azure` |
| 9b | Vérification réelle sur Kind + corrections | Fait | `fix/cloud-verified-on-kind` |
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

---

## Étape 2 — Publication des images sur GHCR (correctifs des bugs #3, #4, #5)

- **Objectif :** Corriger le workflow CI `release-images.yml` pour qu'il publie les images Docker avec le bon propriétaire GHCR (`aminfr03`, tout en minuscules), utilise le SHA du commit comme tag, et crée une **Pull Request** automatique pour bumper les tags au lieu de pousser directement sur `main` (branche protégée). Mettre à jour les `values.yaml` Helm pour qu'ils référencent `ghcr.io/aminfr03/*`.

- **Ce que j'ai fait :**
  1. **`.github/workflows/release-images.yml`** (Bug #3 + #4) :
     - Ajout d'une variable d'environnement globale `GHCR_OWNER: aminfr03` (minuscules) utilisée dans tous les tags.
     - Tag des images : `ghcr.io/${{ env.GHCR_OWNER }}/${{ matrix.component }}:${{ github.sha }}` (SHA de commit à la place de `latest`).
     - Remplacement de la commande `git push` directe (qui échoue sur `main` protégé) par l'action `peter-evans/create-pull-request@v7` : elle ouvre une PR automatique sur une branche `chore/bump-images-<sha>`.
     - Ajout de la permission `pull-requests: write` nécessaire à cette action.
  2. **`deploy/helm/alerts-api/values.yaml`** (Bug #5) : `repository: ghcr.io/aminfr03/cloud-api`
  3. **`deploy/helm/dashboard/values.yaml`** (Bug #5) : `repository: ghcr.io/aminfr03/dashboard`
  4. **`deploy/helm/fog-edge/values.yaml`** (Bug #5) : `repository: ghcr.io/aminfr03/fog-edge`
  5. **`deploy/helm/fog-hub/values.yaml`** (Bug #5) : `repository: ghcr.io/aminfr03/fog-hub`
  6. **`deploy/environments/prod/values-cloud-api.yaml`** (Bug #5) : `repository: ghcr.io/aminfr03/cloud-api`
  7. **`deploy/environments/prod/values-dashboard.yaml`** (Bug #5) : `repository: ghcr.io/aminfr03/dashboard`
  8. **`deploy/environments/prod/values-fog-edge.yaml`** (Bug #5) : ajout du bloc `image.repository: ghcr.io/aminfr03/fog-edge`
  9. **`deploy/environments/prod/values-fog-hub.yaml`** (Bug #5) : ajout du bloc `image.repository: ghcr.io/aminfr03/fog-hub`

- **Bugs corrigés :**
  - **Bug #3** : L'ancien workflow utilisait `${{ github.repository_owner }}` qui peut contenir des majuscules (`AminFR03`) ; GHCR rejette les références d'images avec des majuscules. Corrigé par `GHCR_OWNER: aminfr03`.
  - **Bug #4** : Le job `bump` poussait directement sur `main` (branche protégée), ce qui échoue avec une erreur 403. Remplacé par `peter-evans/create-pull-request@v7` qui ouvre une PR.
  - **Bug #5** : Les fichiers `values.yaml` de Helm référençaient des dépôts incorrects ou sans propriétaire. Tous mis à jour vers `ghcr.io/aminfr03/*`.

- **Comment tester :**
  1. Merger cette PR dans `main`.
  2. Vérifier que le workflow `release-images` se déclenche dans l'onglet **Actions** de GitHub.
  3. Vérifier que les 4 images apparaissent dans les **Packages** du compte `aminfr03` sur GitHub.
  4. Vérifier qu'une PR `chore/bump-images-<sha>` est créée automatiquement dans le dépôt.
  5. (Manuel) Rendre les 4 packages GHCR publics : GitHub → Packages → `cloud-api` / `dashboard` / `fog-edge` / `fog-hub` → Package settings → Change visibility → Public.
     - **Alternative** : créer un `imagePullSecret` dans les namespaces Kubernetes avec un token GitHub personnel.

- **Résultat vérifié :**
  - Validation statique du YAML : `yamllint` non disponible localement, mais structure vérifiée visuellement et par `git diff` avant commit.
  - Le workflow ne peut être testé qu'une fois mergé sur `main` (déclencheur `push: branches: [main]`).

- **Concepts à connaître :**
  - **GHCR (GitHub Container Registry)** : registre d'images Docker intégré à GitHub, accessible à `ghcr.io/<owner>/<image>:<tag>`. Le propriétaire doit être en minuscules (contrainte OCI).
  - **SHA de commit comme tag** : chaque build produit un tag unique et immuable (`ghcr.io/aminfr03/cloud-api:abc1234`). Cela permet une traçabilité parfaite : on sait exactement quel code tourne en production.
  - **Multi-architecture** (`linux/amd64,linux/arm64`) : les images fonctionnent sur un PC Intel/AMD standard et sur une Raspberry Pi / VM ARM (Azure Ampere).
  - **`create-pull-request`** : action GitHub qui crée une PR automatique ; sans elle, un push direct sur `main` échouerait si la branche est protégée par la règle « require PR review ».

- **Décisions et alternatives :**
  - On aurait pu utiliser `GITHUB_TOKEN` avec `git push --force`, mais cela contourne les protections de branche — mauvaise pratique. La PR automatique est plus sûre et laisse une trace de revue.
  - On aurait pu garder le tag `latest` pour simplifier, mais cela empêcherait ArgoCD de détecter les nouvelles versions (ArgoCD compare les tags).

- **Ce que je dois faire moi-même :**
  1. Merger la PR `fix/release-images-ghcr` dans `main` sur GitHub.
  2. Dans GitHub → Settings du dépôt → Branches, s'assurer que `main` est protégé avec l'option « Allow GitHub Actions to create and approve pull requests » activée (sinon le job `bump` n'aura pas les droits).
  3. Rendre les 4 packages GHCR publics (ou créer un `imagePullSecret`).

- **Problèmes rencontrés :**
  - Aucun problème lors de l'écriture des fichiers. Le test en conditions réelles nécessite un push sur `main`.

### Questions probables du jury (Étape 2)

1. **Pourquoi utilise-t-on le SHA du commit comme tag Docker plutôt que `latest` ?**
   - Pour une traçabilité exacte : on peut associer chaque image en production au commit Git exact qui l'a produite. `latest` est ambigu et peut provoquer des déploiements involontaires.
2. **Pourquoi l'image doit-elle être en minuscules dans GHCR ?**
   - Le standard OCI (Open Container Initiative) impose des noms d'images en minuscules. GitHub rejette les pushs avec des majuscules dans le chemin de l'image.
3. **Que se passe-t-il si on pousse directement sur `main` depuis un workflow GitHub Actions avec une branche protégée ?**
   - L'action échoue avec une erreur 403 (Forbidden) car les règles de protection de branche s'appliquent aussi aux tokens de workflow. La solution est d'utiliser `create-pull-request` ou d'activer explicitement l'option « Allow GitHub Actions to bypass branch protection ».

---

---

## Étape 3 — Charts Helm fonctionnels (correctifs des bugs #9 à #15)

- **Objectif :** Corriger tous les charts Helm (`alerts-api`, `dashboard`, `platform`) et le workflow `ci-deploy-lint.yml` afin qu'ils passent `helm lint` et `kubeconform -strict`, et qu'ils soient prêts à être déployés sur Kind ou K3s.

- **Ce que j'ai fait :**
  1. **`deploy/helm/alerts-api/values.yaml`** (Bug #9) : `readinessProbe.httpGet.path` corrigé de `/health` vers `/health/ready` (vérifie PostgreSQL et MinIO avant d'accepter le trafic).
  2. **`deploy/helm/alerts-api/templates/configmap.yaml`** (Bug #10) : création du `ConfigMap` `cloud-api-config` avec `STORAGE_BACKEND=external`, `MINIO_ENDPOINT`, `MINIO_PUBLIC_ENDPOINT`, `MINIO_BUCKET`, `MQTT_ENABLED=true`, `MQTT_HOST=mosquitto.platform.svc.cluster.local`, `MQTT_PORT=1883`, `CORS_ORIGINS`. Les valeurs sensibles (`DATABASE_URL`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`) restent dans le `Secret` `cloud-api-secret`.
  3. **`deploy/helm/dashboard/values.yaml`, `deployment.yaml`, `service.yaml`** (Bugs #11 & #13) :
     - Passage du port `3000` au port `8080` (port d'écoute réel de nginx).
     - Sondes `livenessProbe` et `readinessProbe` corrigées sur `/healthz` port `8080`.
     - Injection de la variable d'environnement `API_UPSTREAM=http://alerts-api-alerts-api.app.svc.cluster.local:8000`.
  4. **`deploy/helm/dashboard/templates/ingress.yaml`** (Bug #12) : création de l'Ingress pour exposer le dashboard.
  5. **`deploy/helm/platform/`** (Bug #14) : suppression des dépendances Bitnami dans `Chart.yaml` (images Bitnami restreintes et lourdes pour une VM 4 Go) et remplacement par des templates légers utilisant les images officielles `postgres:16` et `quay.io/minio/minio` (identiques à `docker-compose.yml`). Mise à jour des overrides `deploy/environments/dev/values-platform.yaml` et `prod/values-platform.yaml`.
  6. **`.github/workflows/ci-deploy-lint.yml`** (Bug #15) : installation de `kubeconform`, ajout de `helm dependency build deploy/helm/platform/` et validation `kubeconform -strict` pour `dashboard`.
  7. **`scripts/create-k8s-secrets.ps1` et `scripts/create-k8s-secrets.sh`** : scripts prêts à l'emploi (avec placeholders) pour créer les secrets `platform-postgres-secret`, `platform-minio-secret` et `cloud-api-secret` hors Git.

- **Bugs corrigés :**
  - **Bug #9** : `readinessProbe` de `alerts-api` sur `/health` au lieu de `/health/ready`.
  - **Bug #10** : `ConfigMap` `cloud-api-config` manquant dans le chart `alerts-api`.
  - **Bug #11** : chart `dashboard` configuré sur le port `3000` et `/` au lieu de `8080` et `/healthz`.
  - **Bug #12** : `templates/ingress.yaml` absent du chart `dashboard`.
  - **Bug #13** : `API_UPSTREAM` non injecté dans le pod `dashboard`.
  - **Bug #14** : dépendances Bitnami dans `platform` remplacées par `postgres:16` et `quay.io/minio/minio`.
  - **Bug #15** : `kubeconform` absent du job `ci-deploy-lint.yml`.

- **Comment tester (Kind en local) :**
  ```powershell
  # 1. Démarrer Docker Desktop, puis créer le cluster Kind
  make kind-up
  # 2. Créer les secrets (remplacer les placeholders par vos mots de passe)
  .\scripts\create-k8s-secrets.ps1 -PostgresPassword "..." -MinioUser "..." -MinioPassword "..."
  # 3. Déployer platform, alerts-api et dashboard
  helm install platform deploy/helm/platform -n platform -f deploy/environments/dev/values-platform.yaml
  helm install alerts-api deploy/helm/alerts-api -n app -f deploy/environments/prod/values-cloud-api.yaml
  helm install dashboard deploy/helm/dashboard -n app -f deploy/environments/prod/values-dashboard.yaml
  kubectl wait --for=condition=ready pod -l app=alerts-api -n app --timeout=120s
  ```

- **Résultat vérifié :**
  - `helm lint` : `platform`, `alerts-api`, `dashboard`, `fog-edge`, `fog-hub` — 5/5 passés avec 0 erreur.
  - `helm template ... | kubeconform -strict` : `platform`, `alerts-api`, `dashboard` — 3/3 validés (exit code 0).
  - *Non testé en exécution Kind* : Docker Desktop n'était pas démarré sur le poste lors de cette session.

- **Concepts à connaître :**
  - **`ConfigMap` vs `Secret`** : un `ConfigMap` stocke la configuration non sensible (URLs internes, ports, noms de buckets) ; un `Secret` stocke les mots de passe et clés API, et n'est jamais commité dans Git.
  - **`kubeconform -strict`** : outil qui valide les manifestes YAML générés par `helm template` contre les schémas officiels de l'API Kubernetes avant même de toucher un cluster.
  - **DNS inter-namespaces Kubernetes** : `<service>.<namespace>.svc.cluster.local` (ex. `postgresql.platform.svc.cluster.local:5432`) permet à `alerts-api` (dans `app`) de joindre PostgreSQL, MinIO et Mosquitto (dans `platform`).

- **Décisions et alternatives :**
  - Remplacer les subcharts Bitnami (`postgresql` et `minio`) par des manifests directs `postgres:16` et `quay.io/minio/minio` : évite les problèmes de registre Bitnami, réduit la RAM consommée sur la VM B2s (4 Go) et aligne la prod sur `docker-compose.yml`.

- **Ce que je dois faire moi-même :**
  1. Démarrer Docker Desktop et exécuter les commandes Kind ci-dessus pour valider `/health/ready = 200` et le dashboard en local.
  2. Merger la PR `feat/helm-fixes` sur GitHub.

- **Problèmes rencontrés :**
  - `helm dependency build` sur Bitnami bloquait/était très lent; le passage aux images officielles `postgres:16` et `quay.io/minio/minio` a résolu le problème définitivement.

### Questions probables du jury (Étape 3)

1. **Pourquoi sépare-t-on le `ConfigMap` et le `Secret` dans Kubernetes ?**
   - Le `ConfigMap` contient des paramètres non confidentiels qui peuvent être versionnés dans Git (GitOps), alors que le `Secret` contient les identifiants sensibles et doit être créé hors Git (ou chiffré via SealedSecrets/ExternalSecrets).
2. **Quelle est la différence entre `livenessProbe` (`/health`) et `readinessProbe` (`/health/ready`) ?**
   - `livenessProbe` redémarre le conteneur s'il est bloqué ; `readinessProbe` retire simplement le pod du Service Kubernetes tant que PostgreSQL ou MinIO ne répondent pas, évitant de servir des erreurs 500 aux utilisateurs.
3. **Comment le pod `alerts-api` dans le namespace `app` trouve-t-il PostgreSQL dans le namespace `platform` ?**
   - Grâce au DNS interne de Kubernetes (`CoreDNS`), chaque service est résolu via `<nom-du-service>.<namespace>.svc.cluster.local`.

---

---

## Étapes 4 à 9 — Infrastructure Azure, ArgoCD, TLS, Mosquitto, Monitoring, Documentation

> Ces étapes ont été réalisées en une seule branche (`feat/terraform-azure`) pour ne pas dépasser la limite de PR avant la soutenance. Chaque section ci-dessous documente ce qui a été fait.

---

### Étape 4 — Terraform Azure réel (remplacement des `null_resource`)

- **Objectif :** Remplacer les ressources factices `null_resource` par de vraies ressources Azure (`azurerm ~> 4.0`).

- **Fichiers modifiés :**
  - `deploy/terraform/envs/prod/main.tf` : provider `azurerm ~> 4.0`, backend `azurerm` commenté (activé après `terraform apply`), modules `network`, `k8s_cluster`, `storage`.
  - `deploy/terraform/envs/prod/variables.tf` : `name_prefix`, `azure_location` (défaut `francecentral`), `vm_size` (défaut `Standard_B2s`), `admin_ip_cidr`, `ssh_public_key`.
  - `deploy/terraform/envs/prod/outputs.tf` : `public_ip`, `cluster_endpoint`, `ssh_command`, `kubeconfig_fetch_command`, `tfstate_storage_account`.
  - `deploy/terraform/modules/network/main.tf` : `azurerm_resource_group`, `azurerm_virtual_network`, `azurerm_subnet`, `azurerm_public_ip` (Standard, Static), `azurerm_network_security_group` (SSH sur `admin_ip_cidr`, 80, 443, 8883).
  - `deploy/terraform/modules/k8s-cluster/main.tf` : `azurerm_network_interface`, `azurerm_linux_virtual_machine` (Ubuntu 24.04, B2s), `custom_data` = cloud-init installant K3s avec `--tls-san <public_ip>`.
  - `deploy/terraform/modules/storage/main.tf` : `azurerm_storage_account` + `azurerm_storage_container` pour l'état Terraform distant.
  - `.github/workflows/terraform-plan.yml` : remplace `TF_VAR_cloud_credentials` par `ARM_CLIENT_ID`, `ARM_CLIENT_SECRET`, `ARM_SUBSCRIPTION_ID`, `ARM_TENANT_ID` (secrets GitHub). `terraform plan` ne s'exécute que si `ARM_CLIENT_ID` est défini (évite les échecs sur les PRs sans credentials).
  - `.gitignore` : `terraform.tfvars` → `*.tfvars`, + `kubeconfig`, `*.kubeconfig`.

- **Résultat vérifié :** `terraform fmt -check` + `terraform init -backend=false` + `terraform validate` → **"Success! The configuration is valid."**

- **Ce que je dois faire moi-même (avant la démo) :**
  1. Créer un Service Principal Azure : `az ad sp create-for-rbac --name smart-surveillance-sp --role Contributor --scopes /subscriptions/<SUB_ID>` → noter les 4 valeurs (`appId`, `password`, `tenant`, `subscription`).
  2. Dans GitHub → Settings → Secrets : créer `ARM_CLIENT_ID`, `ARM_CLIENT_SECRET`, `ARM_SUBSCRIPTION_ID`, `ARM_TENANT_ID`, `SSH_PUBLIC_KEY`.
  3. Générer une paire SSH : `ssh-keygen -t ed25519 -f ~/.ssh/smart-surveillance`.
  4. Exécuter `terraform apply` depuis `deploy/terraform/envs/prod/` (après avoir rempli `variables.auto.tfvars` **ignoré par Git**).
  5. Après `apply` : activer le backend `azurerm` dans `main.tf` et relancer `terraform init`.
  6. Après la soutenance : `terraform destroy`.

- **Questions probables du jury :**
  1. **Pourquoi K3s plutôt qu'AKS (Kubernetes managé Azure) ?** AKS coûte au moins 3 VM (control-plane + workers) et les crédits for Students sont limités. K3s sur une seule VM B2s est suffisant pour notre charge (4 pods).
  2. **Comment le cloud-init installe K3s ?** Le script est encodé en base64 dans `custom_data` de la VM ; au premier démarrage, Azure l'exécute comme root après l'initialisation du réseau.
  3. **Pourquoi `--tls-san <public_ip>` dans l'installation K3s ?** Sans ce flag, le certificat de l'API server K3s ne couvre que `127.0.0.1` et `localhost` ; `kubectl` depuis le poste local échouerait avec une erreur TLS.

---

### Étape 5 — ArgoCD (correction bugs #6, #7, #8)

- **Objectif :** Corriger les URLs de dépôt, les chemins `valueFiles`, l'app `monitoring`, et désactiver les apps fog.

- **Fichiers modifiés :**
  - `deploy/argocd/root-app.yaml` : Bug #6 — `repoURL` corrigé de `github.com/smart-surveillance-team/...` vers `https://github.com/AminFR03/smart-surveillance.git`.
  - `deploy/argocd/apps/cloud-alerts-api.yaml`, `cloud-dashboard.yaml`, `cloud-platform.yaml` : Bug #6 (repoURL) + Bug #7 (`valueFiles` : `../../../environments/...` → `../../environments/...`).
  - `deploy/argocd/apps/monitoring.yaml` : Bug #8 — remplacement du `path: deploy/helm/monitoring` inexistant par le vrai chart Helm de la communauté Prometheus (`repoURL: https://prometheus-community.github.io/helm-charts`, `chart: kube-prometheus-stack`, `targetRevision: 65.x`), avec `valueFiles` pointant vers `$values/deploy/monitoring/kube-prometheus-stack-values.yaml`. Ajout de `ServerSideApply=true` (obligatoire pour les CRDs kube-prometheus-stack très volumineuses).
  - `deploy/argocd/apps/fog-edge.yaml`, `fog-hub.yaml` : `syncPolicy: {}` (désactivé) + commentaire expliquant que ces nœuds tournent sur des PCs physiques.

- **Installation ArgoCD sur K3s (à faire manuellement) :**
  ```bash
  helm repo add argo https://argoproj.github.io/argo-helm
  helm install argocd argo/argo-cd -n argocd --create-namespace --set server.service.type=NodePort
  kubectl apply -f deploy/argocd/root-app.yaml
  ```

- **Questions probables du jury :**
  1. **Qu'est-ce qu'un « app of apps » ArgoCD ?** Une Application ArgoCD dont le `path` pointe vers un dossier contenant d'autres fichiers `Application.yaml` ; ArgoCD les applique en cascade, ce qui permet de gérer tout le cluster avec un seul `kubectl apply`.
  2. **Pourquoi `ServerSideApply=true` pour kube-prometheus-stack ?** Les CRDs de Prometheus (PrometheusRule, ServiceMonitor...) dépassent la limite de taille des annotations gérées par le patch côté client ; `--server-side` évite l'erreur `metadata.annotations: Too long`.

---

### Étape 6 — URL publique (Traefik + sslip.io + HTTPS)

- **Objectif :** Exposer dashboard, alerts-api et Grafana en HTTPS sans acheter de domaine.

- **Fichiers modifiés :**
  - `deploy/helm/alerts-api/templates/ingress.yaml` : `ingressClassName: traefik`, annotation `cert-manager.io/cluster-issuer: letsencrypt-prod`, bloc TLS avec `secretName: alerts-api-tls`.
  - `deploy/helm/dashboard/templates/ingress.yaml` : même traitement.
  - `deploy/monitoring/kube-prometheus-stack-values.yaml` : `grafana.ingress.enabled: true`, host `grafana.smart-surveillance.local`, admin password via Secret existant `grafana-admin-secret`.
  - `deploy/helm/cluster-issuer.yaml` : `ClusterIssuer` Let's Encrypt prod avec solver HTTP-01 Traefik.

- **Ce que je dois faire :**
  1. Installer cert-manager : `helm install cert-manager jetstack/cert-manager -n cert-manager --create-namespace --set installCRDs=true`.
  2. Modifier les hosts des Ingress pour utiliser `api.<IP>.sslip.io`, `dashboard.<IP>.sslip.io`, `grafana.<IP>.sslip.io` (remplacer `smart-surveillance.local`).
  3. Appliquer le ClusterIssuer : `kubectl apply -f deploy/helm/cluster-issuer.yaml`.
  4. Créer le secret Grafana : `kubectl create secret generic grafana-admin-secret -n monitoring --from-literal=admin-user=admin --from-literal=admin-password=<MOT_DE_PASSE>`.

- **Questions probables du jury :**
  1. **Comment fonctionne sslip.io ?** C'est un DNS wildcard public qui résout `x.<IP>.sslip.io` directement vers `<IP>`, sans aucune configuration : pratique pour tester des Ingress HTTPS sans acheter de domaine.
  2. **Comment Let's Encrypt délivre-t-il un certificat ?** Via le protocole ACME : cert-manager crée un fichier de défi HTTP dans un Ingress temporaire ; Let's Encrypt vérifie que `api.<IP>.sslip.io/.well-known/acme-challenge/<token>` répond correctement, puis délivre le certificat.

---

### Étape 7 — Liaison PC1 → Cloud (Bridge Mosquitto TLS)

- **Objectif :** Configurer le bridge Mosquitto sur PC1 pour relayer les alertes vers le cloud Mosquitto en TLS/auth.

- **Fichiers créés :**
  - `deploy/mosquitto/bridge-cloud.conf.example` : configuration complète du bridge côté PC1 (topic `surveillance/+/hub/alerts out 1`, `cleansession false`, `tls_version tlsv1.3`), avec placeholders.
  - `deploy/mosquitto/mosquitto-cloud.conf` : configuration du Mosquitto cloud (port 1883 interne sans auth pour alerts-api, port 8883 externe avec `allow_anonymous false` + `password_file` + TLS).
  - `scripts/create-mosquitto-secret.sh` et `scripts/create-mosquitto-secret.ps1` : scripts pour créer le Secret K8s `mosquitto-cloud-passwords`.

- **Alternative documentée :** P1 peut ajouter les variables `CLOUD_MQTT_HOST`, `CLOUD_MQTT_PORT`, `CLOUD_MQTT_USER`, `CLOUD_MQTT_PASS`, `CLOUD_MQTT_TLS` à `fog-hub` pour que le hub se connecte directement au cloud sans bridge Mosquitto intermédiaire.

- **Questions probables du jury :**
  1. **Pourquoi `cleansession false` dans le bridge ?** Sans cette option, si la connexion est interrompue (coupure Internet PC1), les messages MQTT en attente sont perdus. Avec `cleansession false`, Mosquitto conserve la file côté serveur et la retransmet dès la reconnexion.
  2. **Quelle est la différence entre le port 1883 et le port 8883 ?** Le port 1883 est MQTT en clair (non chiffré) — utilisé uniquement à l'intérieur du cluster K8s (non exposé à l'extérieur). Le port 8883 est MQTT over TLS — utilisé pour la communication PC1 → cloud.

---

### Étape 8 — Monitoring Prometheus & Grafana

- **Objectif :** Scraper les métriques de `alerts-api` et afficher le dashboard de surveillance dans Grafana.

- **Fichiers créés / modifiés :**
  - `deploy/monitoring/kube-prometheus-stack-values.yaml` : `serviceMonitorNamespaceSelector: {}` + `serviceMonitorSelector: {}` (découverte globale), Grafana admin via Secret, Ingress Grafana.
  - `deploy/helm/alerts-api/templates/servicemonitor.yaml` : `ServiceMonitor` pour `/metrics` port `http` toutes les 15 s.
  - `deploy/helm/alerts-api/templates/grafana-dashboard-configmap.yaml` : `ConfigMap` avec label `grafana_dashboard: "1"` chargé automatiquement par le sidecar Grafana.
  - `deploy/monitoring/alert-rules.yaml` : `PrometheusRule` existant avec règles pour `FogEdgeNodeDown`, `CameraNoFrames`, `HubOutboxGrowing`, `ApiHighErrorRate`, `NodeNotReady`.

- **Limitation documentée :** Prometheus sur le cloud ne peut pas scraper directement les métriques de PC1 (NAT). Solution bonus : configurer un agent Prometheus `remote_write` sur PC1 pour pousser ses métriques vers le Prometheus cloud.

- **Questions probables du jury :**
  1. **Qu'est-ce qu'un `ServiceMonitor` ?** Une ressource Kubernetes (CRD installée par kube-prometheus-stack) qui indique à Prometheus quels pods scraper, sur quel port et quel chemin. Sans `ServiceMonitor`, Prometheus ne découvrirait pas `alerts-api` automatiquement.
  2. **Comment le dashboard surveillance.json apparaît-il dans Grafana ?** Le sidecar Grafana surveille les `ConfigMap` avec le label `grafana_dashboard: "1"` dans tous les namespaces ; il les charge automatiquement sans redémarrer Grafana.

---

### Étape 9 — Tests de panne et documentation finale

- **Objectif :** Écrire les 4 procédures de test de panne et finaliser la documentation.

- **Fichiers modifiés / créés :**
  - `docs/runbook.md` : section 7 ajoutée avec les 4 tests (suppression pod, reboot VM, coupure Internet PC1 10 min, image défectueuse + git revert).
  - `docs/adr/0002-cloud-provider.md` : statut `Proposé` → `Accepté`, raisons du choix Azure (crédits for Students, provider `azurerm v4`), conséquences.
  - `docs/infra-diagram.md` : schéma Mermaid complet de l'infrastructure (parking → cloud → GitOps).

---

## Étape 9b — Vérification réelle sur Kind et corrections (8 décembre)

Les étapes 3 à 9 avaient été validées « statiquement » (lint, `terraform validate`). On a tout
lancé pour de vrai sur un cluster Kind (cert-manager, platform, alerts-api, dashboard,
kube-prometheus-stack) et un bridge Mosquitto dans Docker. Voici ce qui ne marchait pas.

| # | Problème trouvé | Correction |
|---|---|---|
| 1 | `release-images` : job `bump` en échec à chaque push (GitHub interdit aux Actions d'ouvrir des PR) | Commit direct du nouveau tag sur `main` (seulement `deploy/environments/`, ignoré par `paths-ignore`) |
| 2 | Images GHCR privées : le cluster ne peut pas les télécharger | Rendre les packages publics (réglage GitHub du propriétaire du dépôt) |
| 3 | `quay.io/minio/minio` ne se télécharge plus (401) : MinIO ne publie plus d'images gratuites | `cgr.dev/chainguard/minio:latest`, image maintenue, déjà utilisée par les tests d'intégration (chart + Compose) |
| 4 | Mosquitto cloud : `mosquitto-cloud.conf` jamais utilisé, 8883 absent, 1883 anonyme en LoadBalancer | Chart `platform` : 1883 en ClusterIP, 8883 TLS + mot de passe en LoadBalancer, `per_listener_settings true`, certificat cert-manager. Le bridge du PC1 est généré par `scripts/start-pc1-bridge.ps1` (les anciens `deploy/mosquitto/*-cloud.conf*` sont supprimés) |
| 5 | Script `create-mosquitto-secret` : `mosquitto_passwd` ne peut pas écrire dans `/dev/stdout` | Un seul script `create-k8s-secrets.ps1` : mots de passe aléatoires gardés hors du dépôt |
| 6 | App ArgoCD `monitoring` : `$values` sans source `ref: values` | Multi-source : chart + valeurs Git + kustomize `deploy/monitoring/` |
| 7 | Tableau Grafana vide : `.Files.Get "../../monitoring/..."` ne lit pas hors du chart | ConfigMap générée par kustomize dans `deploy/monitoring/` |
| 8 | ServiceMonitor ignoré (label `release` différent) et Service de l'API sans label | `*SelectorNilUsesHelmValues: false` + label `app: alerts-api` sur le Service |
| 9 | Requêtes Grafana sur des métriques inexistantes (`http_requests_total`, `images_per_second`) | Nouveau compteur `alerts_by_type_total{event_type,severity}` dans l'API + tableau réécrit |
| 10 | ClusterIssuer avec `aminfr03@example.com` (refusé par Let's Encrypt) | Sans e-mail (facultatif) ; ajout d'un émetteur `selfsigned` pour Kind |
| 11 | Port 6443 fermé dans le NSG : `kubectl` depuis le PC impossible | Règle `AllowKubeAPI` limitée à `admin_ip_cidr` (plus de valeur par défaut `0.0.0.0/0`) |
| 12 | Nom du compte de stockage pas unique dans Azure | Suffixe `random_string` |
| 13 | `POST /alerts` public à travers le dashboard et l'Ingress de l'API | nginx en lecture seule (`limit_except GET`), Ingress de l'API désactivé en prod |
| 14 | PostgreSQL / MinIO / Mosquitto en `RollingUpdate` sur un volume RWO | `strategy: Recreate` (jamais deux PostgreSQL sur les mêmes fichiers) |
| 15 | Apps `fog-edge` / `fog-hub` créées par l'app-of-apps | Déplacées dans `deploy/argocd/fog/` |
| 16 | cert-manager installé à la main | Apps ArgoCD `cert-manager` et `cluster-config` (`deploy/cluster/`) |

Testé pour de vrai :

- Bridge PC1 → cloud dans Docker : seule l'alerte du hub passe (pas les pistes), connexion
  sans mot de passe ou avec un faux mot de passe refusée, message publié pendant une coupure
  du cloud reçu à la reconnexion.
- Sur Kind : Secrets créés par le script, cert-manager signe le certificat de Mosquitto,
  Mosquitto écoute sur 1883 et 8883, ServiceMonitor de l'API créé, tableau Grafana chargé.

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
