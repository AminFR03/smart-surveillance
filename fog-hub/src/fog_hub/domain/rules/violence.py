"""Violence detection rule consuming candidate events from edge pose (pure Python)."""

from typing import Any


def evaluate_violence(candidates: list[dict[str, Any]]) -> list[str]:
    """Returns active reason codes for violence events.

    Rules from plan v2 §6.2:
    - 'fight': 2+ persons close, high wrist speed ≥ 1.5 s (from pose candidates).
    - 'person_down': person transitions from upright to prone with another nearby.
    - 'vehicle_impact': person and vehicle bboxes overlap, person falls after.
    """
    reasons: list[str] = []
    for c in candidates:
        t = c.get("candidate_type", "")
        if t == "fight":
            reasons.append("fight")
        elif t == "person_down":
            reasons.append("person_down")
        elif t == "vehicle_impact":
            reasons.append("vehicle_impact")
    return list(set(reasons))

