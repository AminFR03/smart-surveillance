# Règles de détection — Codes de raisons

Ce document liste tous les codes de raisons utilisés dans le champ `reasons` des alertes (voir `contracts/alert-event.schema.json`).

## Catégorie : Vol (`loitering` / `intrusion` / `vehicle_theft`)

| Code | Description | Points | Semaine |
|------|-------------|--------|---------|
| `loitering_near_car` | Personne dans la zone élargie (+30 %) d'une voiture depuis > 20 s | +20 | S3 |
| `vehicle_tour` | Même personne proche d'au moins 3 voitures différentes en 5 min | +25 | S4 |
| `restricted_zone` | Personne dans une zone marquée `restricted` | +30 | S3 |
| `vehicle_intrusion` | Personne collée à une voiture à l'arrêt > 10 s, hors horaires normaux | +30 | S4 |
| `vehicle_theft` | Voiture immobile > 5 min qui démarre vite, personne disparue avant | +60 | S6 |
| `night` | Événement pendant les horaires de nuit (configurés dans `zones.yaml`) | +15 | S3 |
| `multi_camera` | Personne passe de cam-01 à cam-02 en < 60 s (ré-identification) | +15 | S7 |

## Catégorie : Violence (`violence`)

| Code | Description | Points | Semaine |
|------|-------------|--------|---------|
| `fight` | ≥ 2 personnes proches, vitesse des poignets élevée ≥ 1,5 s (pose) | +50 | S6 |
| `person_down` | Personne passe debout → allongée, autre debout à côté > 3 s | +30 | S6 |
| `vehicle_impact` | Personne et véhicule en mouvement se recoupent, chute après | +40 | S8 |

## Score de gravité

| Score | Gravité | Action locale |
|-------|---------|---------------|
| < 30 | `info` | Journalisé, dashboard, **pas d'alarme** |
| 30–59 | `suspect` | Alerte dashboard + notification, **pas de sirène** |
| ≥ 60 | `critical` | **Sirène locale** + notification immédiate + clip prioritaire |

## Anti-spam

- Au plus **une alerte** par groupe de pistes, par type et par cooldown.
- Une alerte existante peut être **mise à jour** (score monte) avec le même `event_id`.
- Cooldown configuré dans `fog-hub` via variable d'environnement `COOLDOWN_SECONDS` (défaut : 30 s).

