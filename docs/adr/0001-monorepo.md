# 0001 – Un seul dépôt pour les trois pistes

- **Statut :** accepté
- **Date :** 2026-11-01

## Contexte

Trois personnes travaillent en parallèle sur le cloud (P1), le fog (P2) et l'infrastructure (P3).
Les trois pistes partagent des contrats (événement MQTT, API REST) et doivent être déployées
ensemble par ArgoCD.

## Décision

Un monorepo `smart-surveillance`. Chaque dossier de premier niveau a un seul responsable
(voir `CONTRIBUTING.md`), sauf `contracts/` et `docs/`, qui sont partagés.

## Conséquences

- Un changement de contrat et son implémentation des deux côtés peuvent être relus ensemble.
- Une seule CI, un seul projet SonarQube (trois modules), un seul tableau de projet.
- CODEOWNERS impose la relecture du responsable de chaque dossier.
- Chaque workflow CI filtre sur son dossier (`paths:`) pour rester rapide.
