"""Zones d'une caméra (contracts/zones.schema.json), en pixels de l'image de la caméra."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Sequence

import yaml

Point = tuple[float, float]


@dataclass(frozen=True)
class Zone:
    name: str
    kind: str  # parking_spots | restricted | entrance | general
    polygon: tuple[Point, ...]


def point_in_polygon(point: Point, polygon: Sequence[Point]) -> bool:
    """Lancer de rayon : vrai si le point est à l'intérieur du polygone."""
    x, y = point
    inside = False
    j = len(polygon) - 1
    for i, (xi, yi) in enumerate(polygon):
        xj, yj = polygon[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def parse_zones(data: dict[str, Any]) -> list[Zone]:
    return [
        Zone(
            name=str(zone["name"]),
            kind=str(zone["kind"]),
            polygon=tuple((float(p[0]), float(p[1])) for p in zone["polygon"]),
        )
        for zone in data.get("zones", [])
    ]


def load_zones_dir(
    directory: Optional[Path], camera_ids: Sequence[str]
) -> dict[str, list[Zone]]:
    """Lit <dossier>/<camera_id>.zones.yaml pour chaque caméra (absent = aucune zone)."""
    zones: dict[str, list[Zone]] = {}
    if directory is None:
        return zones
    for camera_id in camera_ids:
        path = Path(directory) / f"{camera_id}.zones.yaml"
        if path.is_file():
            zones[camera_id] = parse_zones(
                yaml.safe_load(path.read_text(encoding="utf-8"))
            )
    return zones


def restricted_zone_at(point: Point, zones: Sequence[Zone]) -> Optional[str]:
    for zone in zones:
        if zone.kind == "restricted" and point_in_polygon(point, zone.polygon):
            return zone.name
    return None
