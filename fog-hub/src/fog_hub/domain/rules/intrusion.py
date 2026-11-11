"""Zone intrusion detection rule (pure Python)."""

from fog_hub.domain.track_state import TrackHistory


INTRUSION_THRESHOLD_S = 10.0  # Stay in restricted zone > 10 s


def evaluate_intrusion(person: TrackHistory, restricted_zone_names: list[str]) -> list[str]:
    """Returns active reason codes for zone-intrusion events.

    Rules from plan v2 §6.1:
    - 'restricted_zone': person inside a restricted zone (instant).
    - 'vehicle_intrusion': person near a stationary vehicle outside normal hours for > 10 s.
    """
    # Placeholder — full implementation requires zone polygons and schedule config.
    # Will be wired in P1 sprint 3-4 when ZoneChecker data is forwarded by edge.
    return []

