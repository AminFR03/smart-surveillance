# Calibration des zones caméra

Ce guide explique comment définir les zones pour chaque caméra au format YAML.

## Format du fichier de zones (`config/cam-XX.zones.yaml`)

```yaml
camera_id: cam-01
image_width: 1920   # résolution de référence de la caméra
image_height: 1080
night_start: "21:00"  # horaires de nuit (site)
night_end: "06:00"

zones:
  - name: zone-parking-a
    kind: parking_spots      # parking_spots | restricted | entrance | general
    polygon:
      - [100, 400]
      - [800, 400]
      - [800, 900]
      - [100, 900]

  - name: zone-entree
    kind: entrance
    polygon:
      - [0, 0]
      - [200, 0]
      - [200, 300]
      - [0, 300]

  - name: zone-interdite
    kind: restricted
    polygon:
      - [1200, 100]
      - [1920, 100]
      - [1920, 500]
      - [1200, 500]
```

## Outils de calibration

1. Capturer une image de référence depuis la caméra (OpenCV ou VLC).
2. Utiliser [CVAT](https://www.cvat.ai/) ou un script simple pour dessiner les polygones en pixels.
3. Exporter les coordonnées et les copier dans le fichier YAML.
4. Valider le fichier : `python -c "import yaml; yaml.safe_load(open('config/cam-01.zones.yaml'))"`.

## Conseil : Éviter les coordonnées hardcodées

Les polygones sont définis en pixels relatifs à `image_width` × `image_height`.
Si la résolution change (ex. passage 1080p → 720p), le code rescale automatiquement via `rescale_polygon()`.

## Vérification en tests

```python
from fog_edge.domain.zones import parse_zones_dict
import yaml

data = yaml.safe_load(open("fog-edge/config/cam-01.zones.yaml"))
zones = parse_zones_dict(data)
print(f"{len(zones)} zones chargées pour {data['camera_id']}")
```

