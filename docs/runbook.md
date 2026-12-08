# Runbook - Vidéosurveillance Intelligente (Cloud & DevOps)

Document de référence maintenu par **Personne 3 (Cloud / DevOps)**.

---

## 1. Déploiement

### Local (Docker Compose)
```bash
cp .env.example .env
make up
curl http://localhost:8000/health
```

### Cloud Azure (VM + K3s + ArgoCD) — de zéro, environ 20 minutes

Outils sur le PC : `az`, `terraform`, `kubectl`, `helm`, Docker Desktop (PowerShell).

```powershell
# 1. Connexion Azure (compte Azure for Students)
az login
$sub = az account show --query id -o tsv

# 2. Clé SSH (une seule fois)
ssh-keygen -t ed25519 -f $HOME\.ssh\smart-surveillance -N '""'

# 3. Créer la VM (Terraform). admin_ip_cidr = ton IP publique /32 (SSH + kubectl).
$myIp = (Invoke-RestMethod https://api.ipify.org)
cd deploy/terraform/envs/prod
terraform init
terraform apply -var "subscription_id=$sub" -var "admin_ip_cidr=$myIp/32" `
  -var "ssh_public_key=$(Get-Content $HOME\.ssh\smart-surveillance.pub)"
$ip = terraform output -raw public_ip
cd ../../../..

# 4. Récupérer le kubeconfig (attendre ~2 min que K3s démarre)
ssh -i $HOME\.ssh\smart-surveillance azureuser@$ip 'sudo cat /etc/rancher/k3s/k3s.yaml' |
  ForEach-Object { $_ -replace '127.0.0.1', $ip } | Set-Content -Encoding ascii $HOME\.kube\smart-surveillance.yaml
$env:KUBECONFIG = "$HOME\.kube\smart-surveillance.yaml"
kubectl get nodes          # -> Ready

# 5. Mettre l'IP dans les noms d'hôte (sslip.io), puis commit + push
.\scripts\set-public-ip.ps1 -Ip $ip
git add deploy; git commit -m "chore(deploy): public IP of the cloud VM"; git push

# 6. Secrets (mots de passe générés, gardés dans $HOME\.smart-surveillance\secrets.env)
.\scripts\create-k8s-secrets.ps1

# 7. ArgoCD, puis l'app-of-apps : ArgoCD installe tout le reste depuis Git
helm repo add argo https://argoproj.github.io/argo-helm
helm install argocd argo/argo-cd -n argocd --create-namespace --version 7.7.*
kubectl apply -f deploy/argocd/root-app.yaml
kubectl get applications -n argocd   # attendre Synced / Healthy (5 à 10 min)
```

Ce qu'ArgoCD déploie (`deploy/argocd/apps/`) :

| Application | Contenu | Namespace |
|---|---|---|
| `cert-manager` | Certificats HTTPS et MQTT TLS (Let's Encrypt) | `cert-manager` |
| `cluster-config` | Émetteurs `letsencrypt-prod` et `selfsigned` (`deploy/cluster/`) | — |
| `platform` | Mosquitto (1883 interne, 8883 TLS public), PostgreSQL, MinIO | `platform` |
| `alerts-api` | API FastAPI (2 pods) + ServiceMonitor | `app` |
| `dashboard` | React + nginx | `app` |
| `monitoring` | kube-prometheus-stack + règles + tableau Grafana (`deploy/monitoring/`) | `monitoring` |

Les apps `fog-edge` et `fog-hub` sont dans `deploy/argocd/fog/` : ces nœuds sont les PC du
parking, pas le cloud.

Adresses (IP = `terraform output -raw public_ip`) :

| Service | URL |
|---|---|
| Dashboard | `https://dashboard.<IP>.sslip.io` |
| API (Swagger, pas publique) | `kubectl port-forward -n app svc/alerts-api-alerts-api 8000:8000` puis `http://localhost:8000/docs` |
| Grafana (`admin` / `GRAFANA_PASSWORD` de `secrets.env`) | `https://grafana.<IP>.sslip.io` |
| ArgoCD | `kubectl port-forward -n argocd svc/argocd-server 8080:443` puis `https://localhost:8080` (mot de passe : `kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}"`, en base64) |

### Relier le PC1 (parking) au cloud

Copier `$HOME\.smart-surveillance\secrets.env` sur le PC1, puis :

```powershell
.\scripts\start-pc1-bridge.ps1 -CloudHost mqtt.<IP>.sslip.io
```

Le Mosquitto local du PC1 recopie `surveillance/+/hub/alerts` vers le cloud (TLS 8883 +
mot de passe). Les `.bat` de démo réutilisent ce conteneur `mosquitto` tel quel.

### Images privées (GHCR)

Si les paquets `ghcr.io/aminfr03/*` sont privés, les pods restent en `ImagePullBackOff` (401).
Créer un token GitHub *classic* avec le seul droit `read:packages`, puis :

```powershell
$env:KUBECONFIG = "$HOME\.kube\smart-surveillance-azure.yaml"
kubectl create secret docker-registry ghcr-pull -n app --docker-server=ghcr.io `
  --docker-username=<ton-login-github> --docker-password=<le-token>  # pragma: allowlist secret
```

Les valeurs prod utilisent déjà `imagePullSecrets: [{name: ghcr-pull}]`. Si les paquets
deviennent publics, ce secret ne gêne pas.

### Économiser le crédit

La VM est en `denmarkeast` (seule région « Azure for Students » avec du quota en série B) et
l'arrêt automatique Azure n'y existe pas. Arrêter la VM à la main quand on ne s'en sert pas :

```powershell
az vm deallocate -g smart-surveillance-rg -n smart-surveillance-vm   # arrêt (plus de frais de calcul)
az vm start      -g smart-surveillance-rg -n smart-surveillance-vm   # redémarrage (même IP statique)
```

### Arrêter les frais après la soutenance

```powershell
cd deploy/terraform/envs/prod
terraform destroy -var "subscription_id=$sub" -var "admin_ip_cidr=$myIp/32" -var "ssh_public_key=x"
```

---

## 2. Procédure de Rollback (Retour Arrière GitOps)

Puisque Git est la source unique de vérité :
```bash
# Identifier le commit de bump
git log -n 5 deploy/environments/prod/

# Revenir en arrière
git revert <COMMIT_HASH>
git push origin main
```
ArgoCD détecte la modification sous quelques minutes et applique automatiquement l'ancienne version saine.

---

## 3. Diagnostic & Vérification en cas de Panne

### ArgoCD
```bash
kubectl get applications -n argocd
argocd app get root
argocd app diff <app-name>
```

### Pods et Logs
```bash
kubectl get pods -A
kubectl logs -n platform -l app=mosquitto --tail=100
kubectl logs -n app -l app=alerts-api --tail=100
kubectl logs -n fog -l app=fog-edge --tail=100
```

### Broker Mosquitto
```bash
# Vérifier la connectivité
docker compose exec mosquitto mosquitto_sub -t "surveillance/#" -v
```

### Monitoring Grafana & Prometheus
```bash
kubectl port-forward svc/kube-prometheus-stack-grafana 3000:80 -n monitoring
# Ouvrir le dashboard surveillance.json
```

---

## 4. Ajouter un Nœud Fog (K3s)

1. Récupérer le token du serveur K3s :
   ```bash
   cat /var/lib/rancher/k3s/server/node-token
   ```
2. Sur le nœud fog (Raspberry Pi ou VM Linux) :
   ```bash
   export K3S_URL=https://<SERVER_IP>:6443
   export K3S_TOKEN=<TOKEN>
   bash deploy/k3s/install-fog-node.sh
   ```
3. Vérifier sur le cluster :
   ```bash
   kubectl get nodes --show-labels
   # Le nœud doit avoir role=fog
   ```

---

## 5. Accès et Secrets

- Les secrets ne sont **JAMAIS** commités dans Git.
- **Local** : fichier `.env` ignoré par Git.
- **Cluster** : Secrets Kubernetes (`platform-postgres-secret`, `platform-minio-secret`, `cloud-api-secret`).
- **CI/CD** : GitHub Secrets (`GITHUB_TOKEN`, identifiants Cloud).

---

## 7. Tests de Panne — Procédures Vérifiées

> **Mode d'emploi :** exécuter chaque test, noter le comportement observé, puis remplir le champ *Résultat observé*. Ces tests sont à réaliser devant le jury.

---

### Test 1 — Suppression du pod `alerts-api` (auto-guérison Kubernetes)

**Objectif :** Vérifier que Kubernetes recrée le pod automatiquement (ReplicaSet / Deployment).

```bash
# Supprimer le pod
kubectl delete pod -n app -l app=alerts-api

# Observer le redémarrage (doit passer à Running en < 30 s)
kubectl get pods -n app -w

# Vérifier que le service répond toujours
curl https://api.<IP>.sslip.io/health
```

**Critère de succès :** Le pod est recréé en < 30 s et `/health` répond 200 OK.

**Résultat observé :** *(à remplir lors de la démo)*

---

### Test 2 — Redémarrage de la VM (résilience K3s)

**Objectif :** Vérifier que K3s et toutes les applications redémarrent automatiquement après un reboot de la VM.

```bash
# Depuis la VM :
sudo reboot

# Depuis le poste local, attendre ~2 min puis vérifier :
kubectl get nodes
kubectl get pods -A
curl https://api.<IP>.sslip.io/health/ready
curl https://dashboard.<IP>.sslip.io/healthz
```

**Critère de succès :** Tous les pods sont Running en < 3 min après le reboot.

**Résultat observé :** *(à remplir lors de la démo)*

---

### Test 3 — Coupure de la connexion Internet de PC1 (10 minutes)

**Objectif :** Vérifier que le bridge Mosquitto met les alertes en file d'attente et les retransmet dès la reconnexion.

```bash
# 1. Sur PC1 : couper temporairement la connexion réseau (Wi-Fi off, ou :
netsh interface set interface "Wi-Fi" disabled   # Windows

# 2. Attendre que fog-hub continue de générer des alertes (consultables dans SQLite)
#    Les alertes ne peuvent pas atteindre le cloud pendant la coupure.

# 3. Vérifier l'outbox SQLite sur PC1 :
sqlite3 fog-hub/data/outbox.db "SELECT COUNT(*) FROM outbox;"

# 4. Rétablir la connexion :
netsh interface set interface "Wi-Fi" enabled    # Windows

# 5. Observer que les alertes en attente arrivent dans le dashboard cloud
#    (elles doivent apparaître dans les 5 s suivant la reconnexion).
```

**Critère de succès :** 0 message perdu ; toutes les alertes produites pendant la coupure apparaissent dans le dashboard après reconnexion.

**Résultat observé :** *(à remplir lors de la démo)*

---

### Test 4 — Déploiement d'une image défectueuse puis rollback Git

**Objectif :** Vérifier que le pipeline GitOps détecte un crash loop et qu'un `git revert` restaure l'état sain automatiquement.

```bash
# 1. Simuler une image défectueuse en modifiant le tag dans les values prod :
yq -i '.image.tag = "broken-sha"' deploy/environments/prod/values-cloud-api.yaml
git add deploy/environments/prod/values-cloud-api.yaml
git commit -m "chore(test): deploy broken image"
git push origin main

# 2. Observer ArgoCD déployer la mauvaise image :
argocd app get alerts-api
kubectl get pods -n app -w
# → CrashLoopBackOff ou ImagePullBackOff attendu

# 3. Reverter le commit pour restaurer l'image saine :
git revert HEAD --no-edit
git push origin main

# 4. ArgoCD synchronise automatiquement et restaure l'image précédente
kubectl get pods -n app -w
# → Running en < 2 min
```

**Critère de succès :** ArgoCD resynchro automatiquement après le revert ; le pod passe de CrashLoopBackOff à Running.

**Résultat observé :** *(à remplir lors de la démo)*

---

## 6. Contacts et Responsables

- **Personne 1 (Dev / Craftsmanship)** : API Cloud, Dashboard, Contrats
- **Personne 2 (Fog / IA)** : YOLOv8, OpenCV, Fog detector, Outbox
- **Personne 3 (Cloud / DevOps)** : Docker, Kubernetes, Helm, ArgoCD, Terraform, Monitoring
