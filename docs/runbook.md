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
kubectl logs -n fog -l app=fog-detector --tail=100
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

## 6. Contacts et Responsables

- **Personne 1 (Dev / Craftsmanship)** : API Cloud, Dashboard, Contrats
- **Personne 2 (Fog / IA)** : YOLOv8, OpenCV, Fog detector, Outbox
- **Personne 3 (Cloud / DevOps)** : Docker, Kubernetes, Helm, ArgoCD, Terraform, Monitoring
