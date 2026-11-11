# Contrats

Ce dossier est le **seul** langage commun entre `fog-edge` (P2), `fog-hub` et `cloud-api` (P1),
et le déploiement (P3). Toute modification passe par une PR approuvée par **P1, P2 et P3**.

| Fichier | Qui publie → qui lit | Rôle |
|---|---|---|
| [`mqtt-topics.md`](mqtt-topics.md) | tous | Courtiers, topics, QoS, statut des nœuds |
| [`track-event.schema.json`](track-event.schema.json) | edge → hub | Pistes suivies sur une image |
| [`candidate-event.schema.json`](candidate-event.schema.json) | edge → hub | Événement candidat (pose, proximité…) |
| [`zones.schema.json`](zones.schema.json) | config → edge, hub | Zones et horaires d'une caméra |
| [`alert-event.schema.json`](alert-event.schema.json) | hub → cloud | Alerte finale (`schema_version` 2) |
| [`openapi.yaml`](openapi.yaml) | cloud → dashboard | API REST, **générée** par `cloud-api/scripts/export_openapi.py` |
| [`examples/`](examples) | — | Messages valides, vérifiés par les tests de contrat |

## Règles

- Une rupture incrémente `schema_version`.
- Chaque composant valide ses messages contre ces schémas **dans sa propre CI**
  (tests de contrat) : une incompatibilité casse la PR, pas le jour de l'intégration.
- `openapi.yaml` ne se modifie jamais à la main : changer le code de `cloud-api`, puis
  `cd cloud-api && python scripts/export_openapi.py`.
