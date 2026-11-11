"""Vehicle theft detection rule (pure Python)."""

from fog_hub.domain.track_state import TrackHistory

VEHICLE_STATIONARY_THRESHOLD_S = 300.0  # 5 min stationary before suspicious departure
QUICK_DEPARTURE_SPEED_THRESHOLD = 50.0  # px/s


def evaluate_vehicle_theft(
    vehicle: TrackHistory, persons_nearby: list[TrackHistory]
) -> list[str]:
    """Returns active reason codes for vehicle theft events.

    Rules from plan v2 §6.1:
    - 'vehicle_theft': vehicle stationary > 5 min then departs quickly,
      with person having disappeared from its zone just before.
    """
    # Placeholder — full implementation requires velocity tracking in TrackHistory
    return []
