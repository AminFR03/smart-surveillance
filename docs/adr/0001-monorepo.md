# ADR 0001 : Choix d'un Monorepo pour le Projet

- **Statut** : Accepté
- **Date** : 2026-11-01
- **Décideurs** : Personne 1, Personne 2, Personne 3

## Contexte
Le projet combine trois composantes interdépendantes :
1. Détection locale et capture vidéo sur nœud fog (`fog-detector/`)
2. API Cloud et Tableau de bord (`cloud-api/`, `dashboard/`)
3. Déploiement, GitOps et infrastructure (`deploy/`, `.github/`)

## Décision
Adopter un dépôt Git unique (Monorepo) avec des dossiers bien isolés par responsabilité :
- `cloud-api/` et `dashboard/` : P1
- `fog-detector/` : P2
- `deploy/`, `.github/`, `Makefile`, `docker-compose.yml` : P3
- `contracts/`, `docs/` : partagés

Un fichier `.github/CODEOWNERS` et des règles de protection de branche garantissent les relectures croisées (P1 -> P2 -> P3 -> P1).

## Conséquences
- Partage direct des contrats (`contracts/`).
- Facilité d'orchestration locale avec Docker Compose.
- CI segmentée par chemin (`paths`) pour n'exécuter que les tests pertinents.
