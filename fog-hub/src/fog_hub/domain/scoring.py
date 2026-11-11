"""Gravity scoring engine for the fog-hub (pure Python)."""

from fog_hub.domain.track_state import Severity, severity_from_score


def compute_score(active_reasons: list[str], reason_weights: dict[str, int]) -> int:
    """Sums the weights of active rule reasons and clamps to [0, 100].

    Args:
        active_reasons: list of reason codes currently active for a track group.
        reason_weights: mapping of reason code to point value (from plan v2 §6.1–6.2).

    Returns:
        Integer score in [0, 100].
    """
    total = sum(reason_weights.get(r, 0) for r in active_reasons)
    return min(100, max(0, total))


# Default reason weights from plan v2 Sections 6.1 and 6.2
DEFAULT_REASON_WEIGHTS: dict[str, int] = {
    # Vol (§6.1)
    "loitering_near_car": 20,
    "vehicle_tour": 25,
    "restricted_zone": 30,
    "vehicle_intrusion": 30,
    "vehicle_theft": 60,
    "night": 15,
    "multi_camera": 15,
    # Violence (§6.2)
    "fight": 50,
    "person_down": 30,
    "vehicle_impact": 40,
}


def classify(score: int) -> Severity:
    """Returns the severity level for a given score."""
    return severity_from_score(score)

