"""Loitering detection rule (pure Python)."""

from fog_hub.domain.track_state import TrackHistory


LOITERING_NEAR_CAR_THRESHOLD_S = 20.0  # Configurable, default from plan v2 §6.1
VEHICLE_TOUR_MIN_CARS = 3
VEHICLE_TOUR_WINDOW_S = 300.0  # 5 minutes


def evaluate_loitering(person: TrackHistory, vehicle_histories: list[TrackHistory]) -> list[str]:
    """Returns active reason codes for loitering-type events.

    Rules from plan v2 §6.1:
    - 'loitering_near_car': person near a vehicle for > 20 s.
    - 'vehicle_tour': person near >= 3 different vehicles within 5 min.
    """
    reasons: list[str] = []

    for vehicle in vehicle_histories:
        if _person_near_vehicle(person, vehicle):
            if person.duration_seconds >= LOITERING_NEAR_CAR_THRESHOLD_S:
                reasons.append("loitering_near_car")
                break

    # Vehicle tour: person near multiple different cars — placeholder
    # Full implementation: track set of distinct vehicle IDs in sliding window
    return list(set(reasons))


def _person_near_vehicle(person: TrackHistory, vehicle: TrackHistory) -> bool:
    """Checks if person bbox overlaps expanded vehicle zone (+30%)."""
    p = person.latest
    v = vehicle.latest
    if p is None or v is None:
        return False

    # Expand vehicle box by 30%
    vx1, vy1, vx2, vy2 = v.bbox
    vw = vx2 - vx1
    vh = vy2 - vy1
    vx1 -= vw * 0.15
    vy1 -= vh * 0.15
    vx2 += vw * 0.15
    vy2 += vh * 0.15

    px1, py1, px2, py2 = p.bbox
    # Check intersection
    return not (px2 < vx1 or px1 > vx2 or py2 < vy1 or py1 > vy2)

