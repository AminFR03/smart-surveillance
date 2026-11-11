"""Règle d'intrusion : une personne reste dans une zone interdite (logique pure)."""

from dataclasses import dataclass, field
from datetime import datetime

from fog_hub.domain.track_state import TrackSnapshot, foot_point
from fog_hub.domain.zones import Zone, restricted_zone_at

INTRUSION_MIN_DWELL_S = (
    2.0  # quelques images de suite : une seule image peut se tromper
)


@dataclass
class IntrusionRule:
    """Retourne la zone quand les pieds d'une personne sont dans une zone interdite
    depuis au moins `min_dwell_s` secondes."""

    min_dwell_s: float = INTRUSION_MIN_DWELL_S
    _entered: dict[tuple[str, int], tuple[str, datetime]] = field(default_factory=dict)

    def evaluate(self, person: TrackSnapshot, zones: list[Zone]) -> str | None:
        key = (person.camera_id, person.track_id)
        zone = restricted_zone_at(foot_point(person.bbox), zones)
        if zone is None:
            self._entered.pop(key, None)
            return None
        entered_zone, since = self._entered.setdefault(key, (zone, person.captured_at))
        if entered_zone != zone:
            self._entered[key] = (zone, person.captured_at)
            return None
        dwell = (person.captured_at - since).total_seconds()
        return zone if dwell >= self.min_dwell_s else None

    def forget(self, camera_id: str, track_id: int) -> None:
        self._entered.pop((camera_id, track_id), None)
