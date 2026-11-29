# ADR 0002 : Stratégie Hébergement Cloud & Kubernetes

- **Statut** : Accepté
- **Date** : 2026-11-01
- **Révisé** : 2026-11-29
- **Décideurs** : Personne 3 (DevOps) avec P1 et P2

## Contexte
Le projet requiert une démonstration GitOps complète avec ArgoCD et Prometheus/Grafana. Les clusters Kubernetes managés des hyperscalers (EKS, GKE, AKS) engendrent des coûts fixes élevés. L'équipe dispose de crédits Azure for Students (100 USD).

## Décision
1. **Développement & validation locale** : Kind (1 control-plane) via `make kind-up`.
2. **Cloud cible** : Une seule VM Azure B2s (2 vCPU / 4 GB RAM, Ubuntu 24.04) provisionnée par Terraform `hashicorp/azurerm ~> 4.0`, avec K3s (Traefik ingress intégré).
3. **GitOps** : ArgoCD (chart officiel `argo/argo-cd`) surveille la branche `main` ; toute modification des `deploy/environments/prod/values-*.yaml` est appliquée automatiquement dans les 3 minutes.
4. **Monitoring** : `kube-prometheus-stack` (chart Prometheus Community) avec Grafana et ServiceMonitor pour `alerts-api`.
5. **TLS** : cert-manager + Let's Encrypt via `sslip.io` (aucun achat de domaine).
6. **MQTT PC1 → Cloud** : Bridge Mosquitto natif (port 8883, TLS, authentification par mot de passe).
7. **Fallback** : Démonstration sur Docker Compose + Kind si la VM Azure n'est pas disponible le jour J.

## Raisons du choix Azure vs GCP/AWS
- **Azure for Students** : crédits gratuits sans CB, disponibles immédiatement.
- **Provider Terraform `azurerm`** : mature (v4.x), bien documenté, support natif `azurerm_linux_virtual_machine`.
- **VM B2s** : suffisante pour K3s + 4 pods applicatifs (platform, alerts-api, dashboard, monitoring léger).

## Conséquences
- Coût prévu < 5 € pendant la période de démonstration (VM stoppée entre les répétitions).
- Simplicité de gestion (un seul nœud K3s) tout en conservant des manifestes Kubernetes réels.
- **Limitation** : Prometheus cloud ne peut pas scraper les métriques de PC1 (NAT). Bonus possible : agent Prometheus `remote_write` sur PC1.
