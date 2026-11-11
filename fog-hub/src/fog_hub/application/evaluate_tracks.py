"""Application use case: evaluate track histories against all rules and produce alerts."""

import uuid
from datetime import datetime, timezone
from typing import Any

from fog_hub.domain.scoring import DEFAULT_REASON_WEIGHTS, classify, compute_score
from fog_hub.domain.rules.loitering import evaluate_loitering
from fog_hub.domain.rules.violence import evaluate_violence


def evaluate_tracks(
    persons: list[Any],
    vehicles: list[Any],
    candidates: list[dict[str, Any]],
    site: str,
    hub_node: str,
    camera_ids: list[str],
    zone: str = "unknown",
    is_night: bool = False,
    reason_weights: dict[str, int] | None = None,
) -> dict[str, Any] | None:
    """Evaluates active track histories against detection rules and returns an alert dict or None.

    Returns None when score < 1 (nothing suspicious).
    Returns alert dict (matching alert-event.schema.json v2) otherwise.
    """
    weights = reason_weights or DEFAULT_REASON_WEIGHTS
    active_reasons: list[str] = []

    # Loitering rule
    for person in persons:
        active_reasons.extend(evaluate_loitering(person, vehicles))

    # Violence rule (from pose candidates)
    active_reasons.extend(evaluate_violence(candidates))

    # Night bonus
    if is_night and active_reasons:
        active_reasons.append("night")

    if not active_reasons:
        return None

    score = compute_score(list(set(active_reasons)), weights)
    if score < 1:
        return None

    severity = classify(score)
    event_type = _infer_event_type(active_reasons)

    return {
        "schema_version": 2,
        "event_id": str(uuid.uuid4()),
        "site": site,
        "hub_node": hub_node,
        "event_type": event_type,
        "severity": severity,
        "score": score,
        "reasons": list(set(active_reasons)),
        "cameras": camera_ids,
        "track_ids": [],
        "zone": zone,
        "detected_at": datetime.now(tz=timezone.utc).isoformat().replace("+00:00", "Z"),
        "keyframes_jpeg_base64": [],
        "clip_available": False,
    }


def _infer_event_type(reasons: list[str]) -> str:
    if any(r in reasons for r in ("fight", "person_down", "vehicle_impact")):
        return "violence"
    if "vehicle_theft" in reasons:
        return "vehicle_theft"
    if "restricted_zone" in reasons or "vehicle_intrusion" in reasons:
        return "intrusion"
    return "loitering"

