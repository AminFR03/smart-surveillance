# Dashboard — Interface Web de Supervision

Interface React / TypeScript pour visualiser les alertes en temps réel, filtrer par type et gravité, lire les clips de preuve et valider les alertes.

**Responsable** : Personne 1 (Dev / Craftsmanship)

## Fonctionnalités (Plan v2)

- Tableau des alertes avec filtres par type (`loitering`, `intrusion`, `violence`, `vehicle_theft`) et gravité (`info`, `suspect`, `critical`).
- Lecteur de clip vidéo MP4 servi par l'API via MinIO.
- Affichage des images clés JPEG immédiates.
- Carte interactive des zones caméra (`parking_spots`, `restricted`, `entrance`).
- Bouton de validation opérateur : confirmer / fausse alerte (`PATCH /alerts/{id}/review`).

## Démarrage local

```bash
cd dashboard
npm install
npm run dev
```

