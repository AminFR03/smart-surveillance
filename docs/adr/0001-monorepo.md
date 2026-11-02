# ADR 0001 : Choix d'un Monorepo pour le Projet

- **Statut** : Accepté
- **Date** : 2026-11-01
- **Décideurs** : Personne 1, Personne 2, Personne 3

## Contexte
Le projet combine trois composantes interdépendantes :
1. Détection locale et capture vidéo sur nœud fog (`fog-detector/`)
2. API Cloud et Tableau de bord (`cloud-api/`, `dashboard/`)
3. Déploiement, GitOps et infrastructure (`deploy/`, `.github/`)

Les trois pistes partagent des contrats (événement MQTT, API REST) et doivent être déployées
ensemble par ArgoCD.

## Décision
Adopter un dépôt Git unique (Monorepo) avec des dossiers bien isolés par responsabilité
(voir `CONTRIBUTING.md`) :
- `cloud-api/` et `dashboard/` : P1
- `fog-detector/` : P2
- `deploy/`, `.github/`, `Makefile`, `docker-compose.yml` : P3
- `contracts/`, `docs/` : partagés

Un fichier `.github/CODEOWNERS` et des règles de protection de branche garantissent les relectures croisées (P1 -> P2 -> P3 -> P1).

## Conséquences
- Partage direct des contrats (`contracts/`) : un changement de contrat et son implémentation
  des deux côtés peuvent être relus ensemble.
- Une seule CI, un seul projet SonarQube (trois modules), un seul tableau de projet.
- Facilité d'orchestration locale avec Docker Compose.
- CI segmentée par chemin (`paths`) pour n'exécuter que les tests pertinents.
