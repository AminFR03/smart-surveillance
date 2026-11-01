# 0002 – Architecture hexagonale pour alerts-api

- **Statut :** accepté
- **Date :** 2026-11-01

## Contexte

L'API reçoit des alertes par deux canaux (MQTT et HTTP) et dépend de deux services externes
(PostgreSQL et MinIO). Le projet est évalué sur le TDD et la qualité du code, et PostgreSQL /
MinIO ne seront disponibles dans la pile locale qu'à partir de la semaine 2.

## Décision

Ports et adaptateurs : un domaine en Python pur (`Alert`, règles, ports `AlertRepository`,
`PhotoStorage`, `Clock`), des cas d'usage qui ne parlent qu'aux ports, et des adaptateurs
(PostgreSQL, MinIO, mémoire, MQTT, HTTP) assemblés dans `main.py`.

## Conséquences

- Les tests du domaine et des cas d'usage tournent sans Docker, en moins de 2 secondes.
- Les adaptateurs ont leurs propres tests d'intégration (testcontainers).
- Un peu plus de fichiers qu'une application FastAPI « tout dans les routes ».
- Règle de relecture : `domain/` n'importe jamais une bibliothèque externe.
