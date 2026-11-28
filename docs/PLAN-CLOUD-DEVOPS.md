# Plan Cloud / DevOps — Phase 4 (déploiement)

*Pour : la personne Cloud / DevOps (P3) · Rédigé le 29 novembre 2026 · Fin visée : 9 janvier 2027*

## 0. Le but en une phrase

Un `git push` sur `main` déploie tout seul l'API, le dashboard et la plateforme dans le cloud.
Le dashboard s'ouvre avec une **URL publique**. Les alertes du parking (PC1) arrivent dedans.

**Fini quand :**

- `terraform apply` crée le serveur cloud, `terraform destroy` le supprime.
- ArgoCD déploie `alerts-api`, `dashboard` et `platform` depuis Git.
- Un changement de texte dans le dashboard + `git push` → visible en ligne en moins de 5 min.
- Une alerte levée sur PC1 apparaît dans le dashboard cloud en moins de 5 s.
- Grafana montre les alertes par type et par gravité, et l'état des pods.

## 1. Ce qui existe déjà

Le squelette est là. Mais **beaucoup de fichiers n'ont jamais tourné pour de vrai**.

| Partie | Fichiers | État |
|---|---|---|
| Pile locale | `docker-compose.yml`, `Makefile`, `.env.example` | Existe, le dashboard est cassé (voir tableau 2) |
| Images | `.github/workflows/release-images.yml` | Existe, va échouer (nom en majuscules) |
| Charts Helm | `deploy/helm/{alerts-api,dashboard,platform,fog-edge,fog-hub}` | Existent, plusieurs erreurs |
| ArgoCD | `deploy/argocd/root-app.yaml`, `apps/*.yaml` | Mauvaise URL du dépôt, mauvais chemins |
| Terraform | `deploy/terraform/` | **Que des `null_resource`** (faux), rien n'est créé |
| Monitoring | `deploy/monitoring/` | Valeurs + règles + tableau Grafana, mais l'app ArgoCD pointe vers un dossier qui n'existe pas |
| CI de déploiement | `ci-deploy-lint.yml`, `terraform-plan.yml` | `kubeconform` n'est pas installé dans le job |

## 2. Bugs déjà repérés (à corriger en premier)

| # | Fichier | Problème | Correction |
|---|---|---|---|
| 1 | `docker-compose.yml` (dashboard) | Port `3000:80`, mais nginx écoute sur **8080** | `3000:8080` |
| 2 | `docker-compose.yml` (dashboard) | nginx appelle `http://alerts-api:8000`, mais le service Compose s'appelle `api` | Ajouter `API_UPSTREAM: http://api:8000` |
| 3 | `release-images.yml` | `ghcr.io/${{ github.repository_owner }}` donne `AminFR03` : Docker refuse les majuscules | Mettre le nom en minuscules (`aminfr03`) dans une variable |
| 4 | `release-images.yml` (job `bump`) | Pousse directement sur `main` : bloqué si `main` est protégée | Autoriser `github-actions` à pousser, ou ouvrir une PR auto |
| 5 | `values*.yaml` | Images `ghcr.io/smart-surveillance-team/...` : ce compte n'existe pas | `ghcr.io/aminfr03/...` (et rendre les packages publics, sinon `imagePullSecret`) |
| 6 | `deploy/argocd/**` | `repoURL` = `smart-surveillance-team` ou `VOTRE_ORG` | `https://github.com/AminFR03/smart-surveillance.git`, `targetRevision: main` |
| 7 | `apps/cloud-*.yaml` | `valueFiles: ../../../environments/...` (un niveau de trop) | `../../environments/prod/...` |
| 8 | `apps/monitoring.yaml` | Pointe vers `deploy/helm/monitoring` (n'existe pas) | Utiliser le chart `kube-prometheus-stack` + les valeurs de `deploy/monitoring/` |
| 9 | `helm/alerts-api` | Readiness sur `/health` | `/health/ready` (renvoie 503 si PostgreSQL ou MinIO tombe) |
| 10 | `helm/alerts-api` | Utilise `cloud-api-config` et `cloud-api-secret`, mais personne ne les crée | Ajouter un template ConfigMap ; créer le Secret à la main (jamais dans Git) |
| 11 | `helm/dashboard` | Conteneur, sondes et service sur le port 3000 ; nginx écoute sur 8080 ; la sonde santé est `/healthz` | Tout passer sur 8080, sondes sur `/healthz` |
| 12 | `helm/dashboard` | `ingress.enabled: true` mais **pas de template** `ingress.yaml` | Ajouter le template (copier celui de l'API) |
| 13 | `helm/dashboard` | `API_UPSTREAM` pas défini ; le service de l'API s'appelle `alerts-api-alerts-api` | `env: API_UPSTREAM=http://alerts-api-alerts-api.app.svc:8000` |
| 14 | `helm/platform` | Charts Bitnami : depuis 2025, Bitnami a retiré la plupart de ses images gratuites (à vérifier) | Tester `helm template` + pull ; sinon remplacer par `postgres:16` et `minio/minio` (comme dans Compose) |
| 15 | `ci-deploy-lint.yml` | `kubeconform` jamais installé ; `helm lint platform` sans `helm dependency update` | Ajouter l'étape d'installation et `helm dependency build` |

## 3. Le choix de la cible (à décider le premier jour)

L'ADR 0002 dit déjà : **une seule VM Linux avec K3s** (pas de cluster managé, trop cher).

| Option | Prix | Remarque |
|---|---|---|
| **Azure for Students** (recommandé) | Crédit gratuit, sans carte bancaire | Vérifier que l'e-mail ENIS marche. Provider Terraform `azurerm` |
| Oracle Cloud Free Tier | Gratuit (VM ARM) | Demande une carte bancaire. Nos images sont déjà `arm64` |
| Repli : Kind ou K3s en local | 0 € | Autorisé par le plan final, mais il faut le justifier dans le rapport |

Taille de VM conseillée : 2 vCPU, 4 Go de RAM (ex. Azure `B2s`), Ubuntu 24.04.
Le monitoring (Prometheus + Grafana) consomme beaucoup de RAM : 4 Go est le minimum.

Après le choix : passer l'ADR 0002 en **Accepté** et écrire la vraie raison.

## 4. Les étapes

Chaque étape = une branche + une PR de moins de 400 lignes. Commits du type `fix(helm): ...`, `feat(deploy): ...`.

### Étape 0 — Préparer son poste (30 nov.)

- Installer : Docker Desktop, `kubectl`, `helm`, `terraform`, `kind`, `argocd` (CLI), `yq`.
- Lire : `docs/architecture.md`, `contracts/mqtt-topics.md`, `cloud-api/README.md`, `docs/runbook.md`.
- Faire marcher `make up` sur son PC.

**Fini quand :** `curl http://localhost:8000/health` répond `ok`.

### Étape 1 — Réparer la pile Compose (1–3 déc.)

- Corriger les bugs 1 et 2.
- Envoyer des alertes de test : `python cloud-api/scripts/demo_alerts.py`.
- Avec P1 (Mahmoud) : c'est la base de sa phase 2 (PostgreSQL + MinIO au lieu de la mémoire).

**Fini quand :** on voit les alertes et leurs photos sur `http://localhost:3000`, et elles sont toujours là après `make down` puis `make up`.

### Étape 2 — Images sur GHCR (3–5 déc.)

- Corriger les bugs 3, 4 et 5.
- Rendre les 4 packages GHCR publics (ou créer un `imagePullSecret`).

**Fini quand :** après un push sur `main`, les 4 images existent avec le tag = SHA du commit, et le job `bump` a mis à jour `deploy/environments/prod/values-*.yaml`.

### Étape 3 — Charts Helm qui marchent sur Kind (6–12 déc.)

- Corriger les bugs 9 à 15.
- `alerts-api` : ConfigMap avec `STORAGE_BACKEND=external`, `DATABASE_URL` (service PostgreSQL du namespace `platform`), `MINIO_ENDPOINT`, `MINIO_PUBLIC_ENDPOINT`, `MQTT_ENABLED=true`, `MQTT_HOST=mosquitto.platform.svc`, `CORS_ORIGINS`.
- Secrets créés à la main, **jamais commités** :

  ```bash
  kubectl -n platform create secret generic platform-postgres-secret --from-literal=postgres-password=... --from-literal=user-password=...
  kubectl -n app create secret generic cloud-api-secret --from-literal=MINIO_SECRET_KEY=... --from-literal=DATABASE_URL=...
  ```

- Tester sur Kind : `make kind-up`, puis `helm install` des 3 charts.

**Fini quand :** `helm lint` et `kubeconform` passent dans la CI ; sur Kind, `/health/ready` renvoie 200 et le dashboard affiche les alertes de `demo_alerts.py`.

### Étape 4 — Terraform réel (13–16 déc.)

Remplacer les `null_resource` par de vraies ressources (exemple Azure) :

| Module | Ressources |
|---|---|
| `network` | Resource group, VNet, subnet, IP publique, NSG : SSH (22) **seulement depuis ton IP**, 80, 443, 8883 (MQTT TLS) |
| `k8s-cluster` | VM Ubuntu + `cloud-init` qui installe K3s (`curl -sfL https://get.k3s.io \| sh -`) |
| `storage` | Compte de stockage pour l'état Terraform (`backend "azurerm"`) |

- Sorties (`outputs.tf`) : IP publique, commande SSH, commande pour récupérer le kubeconfig.
- `terraform-plan.yml` : identifiants dans les secrets GitHub (`ARM_CLIENT_ID`, etc.), supprimer `TF_VAR_cloud_credentials` (variable qui n'existe pas).
- Ne jamais commiter `*.tfstate`, `*.tfvars` ni le kubeconfig.

**Fini quand :** `terraform apply` → `kubectl get nodes` montre la VM `Ready` depuis ton PC ; `terraform destroy` supprime tout.

### Étape 5 — ArgoCD sur la VM (16–19 déc.)

- Installer ArgoCD (chart Helm officiel) sur la VM.
- Corriger les bugs 6, 7 et 8.
- Les apps `fog-edge` et `fog-hub` : **ne pas les déployer dans le cloud**. Les nœuds fog sont les PC du parking. Les sortir de `apps/` (ou mettre `syncPolicy` manuel) et l'expliquer dans le rapport.
- `kubectl apply -f deploy/argocd/root-app.yaml`.

**Fini quand :** les 3 apps cloud sont `Synced / Healthy` ; un changement de texte du dashboard + `git push` est en ligne en moins de 5 min ; `git revert` du commit `bump` revient à l'ancienne version.

### Étape 6 — Une vraie URL (20–23 déc.)

- K3s a déjà Traefik comme ingress.
- Nom de domaine gratuit sans achat : `dashboard.<IP>.sslip.io`, `api.<IP>.sslip.io`, `minio.<IP>.sslip.io`.
- HTTPS : `cert-manager` + Let's Encrypt.
- `MINIO_PUBLIC_ENDPOINT` = l'URL publique de MinIO (sinon les photos ne s'affichent pas : l'API renvoie un lien MinIO signé).

**Fini quand :** le dashboard s'ouvre sur un téléphone en 4G, avec les photos.

### Étape 7 — Relier le hub du parking (PC1) au cloud (27 déc. – 2 janv.)

Le hub publie ses alertes en MQTT sur `surveillance/{site}/hub/alerts`. Le code du hub n'a **ni mot de passe ni TLS**. Donc on n'expose pas le hub directement.

**Solution recommandée : bridge Mosquitto** (aucun changement de code) :

- Côté cloud : Mosquitto avec utilisateur + mot de passe + TLS sur le port 8883. Supprimer `allow_anonymous true` pour le cloud.
- Côté PC1 : le Mosquitto local ajoute un bridge qui envoie `surveillance/+/hub/alerts` vers le cloud, QoS 1, avec `cleansession false` (les messages attendent si internet coupe).
- Le hub garde son outbox SQLite : double sécurité.

Si vous préférez que le hub parle directement au cloud : demander à P1 d'ajouter `CLOUD_MQTT_USERNAME`, `CLOUD_MQTT_PASSWORD` et TLS dans `fog-hub` (petit changement, mais c'est son code).

**Fini quand :** une bagarre jouée devant PC1 → alerte dans le dashboard cloud en moins de 5 s ; on coupe internet 2 min → les alertes arrivent après, avec leur heure d'origine, sans doublon.

### Étape 8 — Monitoring (2–6 janv.)

- `kube-prometheus-stack` avec `deploy/monitoring/kube-prometheus-stack-values.yaml`.
- `ServiceMonitor` pour `alerts-api` (`/metrics` sur le port 8000).
- Charger `deploy/monitoring/grafana-dashboards/surveillance.json` par une ConfigMap avec le label `grafana_dashboard: "1"`.
- Appliquer `deploy/monitoring/alert-rules.yaml` (PrometheusRule).
- Grafana derrière l'ingress, avec un mot de passe (Secret).
- Limite à dire : Prometheus du cloud ne peut pas joindre les PC du parking (NAT). Bonus : Prometheus en mode agent sur PC1 avec `remote_write` vers le cloud.

**Fini quand :** Grafana montre les alertes par minute, par type et par gravité ; on arrête l'API et une alerte Prometheus se déclenche.

### Étape 9 — Tests de panne et documentation (6–9 janv.)

Faire chaque test, noter le résultat (durée, ce qu'on voit) dans `docs/runbook.md` :

| Test | Résultat attendu |
|---|---|
| `kubectl delete pod` de l'API | Kubernetes la relance, aucune alerte perdue (le message MQTT est relivré) |
| Redémarrer la VM | Tout revient tout seul, les alertes sont toujours là (volumes persistants) |
| Couper internet de PC1 10 min | Alarme locale OK ; alertes arrivées après, sans doublon |
| Mauvaise image poussée | `git revert` → ArgoCD revient à l'ancienne version |

Mettre à jour : `README.md` (section cloud), `docs/runbook.md`, ADR 0002, et un **schéma d'infra** pour le rapport.

**Fini quand :** les 4 tests sont écrits dans le runbook avec leurs résultats.

### Étape 10 — Démo gelée (10–16 janv.)

- Pas de changement d'infra après le 10 janvier.
- Enregistrer une vidéo de : `git push` → ArgoCD → nouvelle version ; Grafana ; un pod tué qui revient.
- Après la soutenance : `terraform destroy` pour ne pas consommer le crédit.

## 5. Calendrier

| Semaine | Étapes | En parallèle chez P1 |
|---|---|---|
| 29 nov. – 5 déc. | 0, 1, 2 | Documentation, tournage des vidéos |
| 6 – 12 déc. | 3 | Phase 2 : PostgreSQL, MinIO, clips |
| 13 – 19 déc. | 4, 5 | Règle vol de véhicule, évaluation |
| 20 déc. – 9 janv. | 6, 7, 8, 9 | Rapport avec les chiffres |
| 10 – 16 janv. | 10 + 2 répétitions | Slides, soutenance |

**Si le temps manque, couper dans cet ordre (le bas d'abord) :**

1. Images + charts + ArgoCD qui marchent (au minimum sur Kind, justifié).
2. VM cloud + URL publique.
3. Liaison PC1 → cloud.
4. Monitoring Grafana.
5. HTTPS, métriques des PC fog (bonus).

## 6. Règles de travail

- **Ton périmètre :** `deploy/`, `.github/workflows/`, `docker-compose.yml`, `Makefile`, `docs/runbook.md`.
- **Pas à toi (demander à P1) :** `cloud-api/src`, `dashboard/src`, `fog-hub/`, `contracts/`.
- Aucun mot de passe, clé ou kubeconfig dans Git. Le hook `detect-secrets` bloque, ne pas le contourner.
- Pas de push direct sur `main` : PR relue sous 24 h.
- Chaque PR dit : ce qui change, comment tester, ce qui a été vérifié.

## 7. Questions à régler avec P1 (Mahmoud)

- Phase 2 : quand l'API tourne avec PostgreSQL + MinIO dans Compose (base de l'étape 1).
- Les variables d'environnement exactes de l'API en prod (voir `cloud-api/README.md`).
- Bridge MQTT ou mot de passe/TLS dans le hub (étape 7).
- La route d'envoi des clips vidéo : taille max, à prévoir dans l'ingress (`body-size`) et dans MinIO.
