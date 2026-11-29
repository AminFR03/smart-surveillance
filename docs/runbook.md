# Runbook - Vidéosurveillance Intelligente (Cloud & DevOps)

Document de référence maintenu par **Personne 3 (Cloud / DevOps)**.

---

## 1. Déploiement

### Local (Docker Compose)
```bash
cp .env.example .env
make up
# Vérification
curl http://localhost:8000/health
open http://localhost:9001 # MinIO Console
```

### Kubernetes (Kind / K3s)
```bash
# 1. Cluster Kind
make kind-up

# 2. Déploiement plate-forme (Mosquitto, PostgreSQL, MinIO)
helm dependency update deploy/helm/platform
helm install platform deploy/helm/platform -n platform --create-namespace -f deploy/environments/dev/values-platform.yaml

# 3. ArgoCD app-of-apps
kubectl apply -f deploy/argocd/root-app.yaml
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
