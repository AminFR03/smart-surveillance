# fog-hub — Nœud Hub Fog

Courtier MQTT Mosquitto local + moteur de règles, corrélation multi-caméras, score de gravité, outbox SQLite vers le cloud.

**Responsable** : Personne 1 (Dev / Craftsmanship)

## Architecture hexagonale

```
src/fog_hub/
├── domain/          # Logique pure — track_state, règles, scoring, correlation
│   ├── track_state.py      # État des pistes actives, historique de position
│   ├── scoring.py          # Calcul du score de gravité (0-100)
│   ├── correlation.py      # Corrélation multi-caméras
│   ├── ports.py            # Interfaces / protocoles (ABC)
│   └── rules/
│       ├── loitering.py    # Règle : rôdeur autour des voitures
│       ├── intrusion.py    # Règle : zone interdite
│       ├── violence.py     # Règle : bagarre / agression
│       └── vehicle_theft.py  # Règle : vol de voiture
├── application/     # Cas d'usage
│   ├── evaluate_tracks.py  # Évaluation des règles sur les pistes reçues
│   ├── raise_alert.py      # Construction et publication d'une alerte
│   ├── build_clip.py       # Demande de clip vidéo à l'edge
│   └── flush_outbox.py     # Rejeu des alertes en attente vers le cloud
└── adapters/        # Implémentations concrètes
    ├── mqtt_subscriber.py      # Abonné MQTT (pistes et candidats)
    ├── mqtt_cloud_publisher.py # Publieur MQTT vers le cloud
    ├── sqlite_outbox.py        # Outbox SQLite ordonnée
    ├── clip_store.py           # Stockage local des clips MP4
    └── siren.py                # Sirène / alarme locale (console → GPIO)
```

## Démarrage rapide

```bash
cd fog-hub
python -m venv .venv && .venv/Scripts/activate
pip install -e ".[dev]"
pytest tests/unit/ -v
```

