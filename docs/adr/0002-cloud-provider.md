# ADR 0002 : Stratégie Hébergement Cloud & Kubernetes

- **Statut** : Proposé
- **Date** : 2026-11-01
- **Décideurs** : Personne 3 (DevOps) avec P1 et P2

## Contexte
Le projet requiert une démonstration GitOps complète avec ArgoCD et Prometheus/Grafana. Les clusters Kubernetes managés des hyperscalers (EKS, GKE, AKS) engendrent des coûts fixes élevés.

## Décision
1. **Développement & validation locale** : Kind (1 control-plane, 1 worker).
2. **Nœud fog** : K3s agent avec label `role=fog`.
3. **Cloud cible** : Utilisation d'une VM Linux unique avec K3s (ou crédits étudiants cloud gratuit).
4. **Fallback** : Démonstration sur Docker Compose en cas d'indisponibilité du cluster distant.

## Conséquences
- Coût nul ou très faible (< 10€).
- Simplicité de gestion tout en conservant les manifestes et charts Kubernetes réels.
