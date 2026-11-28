# fog-hub — le cerveau local

Reçoit les pistes et les candidats des nœuds fog-edge (MQTT), applique les règles, donne une
gravité et envoie les alertes v2 au cloud. Un hub de secours peut reprendre si le hub actif tombe.

## Architecture hexagonale

```
src/fog_hub/
├── domain/                   # logique pure, sans bibliothèque externe
│   ├── track_state.py        # pistes, point des pieds, Detection
│   ├── zones.py              # zones interdites par caméra
│   ├── scoring.py            # score 0–100 et gravité (info / suspect / critical)
│   ├── standby.py            # quel hub est actif (priorité)
│   ├── ports.py              # interfaces
│   └── rules/                # intrusion, loitering (rôdeur, tour de voitures), violence,
│                             # vehicle_theft (pas encore active)
├── application/
│   ├── evaluate_tracks.py    # HubEngine : messages des caméras → détections
│   ├── raise_alert.py        # AlertDispatcher : fusion multi-caméras, anti-spam, alerte v2
│   ├── standby_gate.py       # hub de secours : réserve et rejeu des détections
│   ├── flush_outbox.py       # rejeu des alertes en attente
│   └── build_clip.py         # demande de clip à une caméra (pas encore branchée)
└── adapters/                 # MQTT (abonné, publieur cloud, lien entre hubs), outbox SQLite,
                              # images clés HTTP, sirène console, stockage de clips
```

## Lancer

```powershell
cd fog-hub
..\fog-edge\.venv\Scripts\python.exe run_hub.py --zones-dir ..\fog-edge\config\epfl
# hub de secours, sur un autre PC :
..\fog-edge\.venv\Scripts\python.exe run_hub.py --zones-dir ..\fog-edge\config\epfl --hub-node hub-2 --priority 2 --mqtt-host <IP du PC1> --outbox data\fog_hub_outbox-hub-2.db
```

Options utiles (`--help` pour toutes) : `--mqtt-host`, `--snapshots cam-01=http://…/snapshot.jpg,…`,
`--fight-wrist-speed 4.0`, `--cooldown 30`, `--night 21-6` (ou `none`), `--outbox`.

## Tests

```powershell
..\fog-edge\.venv\Scripts\python.exe -m pytest tests/unit tests/contract --cov=src
```
