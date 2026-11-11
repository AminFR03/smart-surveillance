"""Règles « rôdeur » : reste près d'une voiture, ou fait le tour de plusieurs voitures."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from fog_hub.domain.track_state import TrackSnapshot, boxes_touch, expand_box

LOITERING_NEAR_CAR_THRESHOLD_S = 20.0  # plan v2 §6.1
VEHICLE_TOUR_MIN_CARS = 3
VEHICLE_TOUR_WINDOW_S = 300.0  # 5 minutes
CAR_MARGIN = 0.30  # boîte de la voiture agrandie de 30 %


@dataclass
class LoiteringRule:
    near_car_s: float = LOITERING_NEAR_CAR_THRESHOLD_S
    tour_min_cars: int = VEHICLE_TOUR_MIN_CARS
    tour_window_s: float = VEHICLE_TOUR_WINDOW_S
    # (caméra, personne) -> (voiture, depuis quand elle est près de cette voiture)
    _near_since: dict[tuple[str, int], tuple[int, datetime]] = field(
        default_factory=dict
    )
    # (caméra, personne) -> voiture -> dernière fois que la personne était près d'elle
    _visited: dict[tuple[str, int], dict[int, datetime]] = field(default_factory=dict)

    def evaluate(
        self, person: TrackSnapshot, vehicles: list[TrackSnapshot]
    ) -> tuple[list[str], list[int]]:
        """Retourne (raisons, voitures concernées)."""
        key = (person.camera_id, person.track_id)
        now = person.captured_at
        near = [
            v
            for v in vehicles
            if boxes_touch(person.bbox, expand_box(v.bbox, CAR_MARGIN))
        ]
        reasons: list[str] = []
        cars: list[int] = []

        if near:
            car = near[0].track_id
            current = self._near_since.get(key)
            if current is None or current[0] != car:
                self._near_since[key] = (car, now)
            elif (now - current[1]).total_seconds() >= self.near_car_s:
                reasons.append("loitering_near_car")
                cars.append(car)
        else:
            self._near_since.pop(key, None)

        visited = self._visited.setdefault(key, {})
        for vehicle in near:
            visited[vehicle.track_id] = now
        limit = now - timedelta(seconds=self.tour_window_s)
        for car_id in [c for c, seen in visited.items() if seen < limit]:
            del visited[car_id]
        if len(visited) >= self.tour_min_cars:
            reasons.append("vehicle_tour")
            cars.extend(c for c in visited if c not in cars)
        return reasons, cars

    def forget(self, camera_id: str, track_id: int) -> None:
        self._near_since.pop((camera_id, track_id), None)
        self._visited.pop((camera_id, track_id), None)
