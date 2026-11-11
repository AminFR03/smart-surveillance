"""Données de test partagées : valeurs valides par défaut, à surcharger champ par champ."""

import base64
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from alerts_api.application.ingest_alert import NewAlert
from alerts_api.domain.alert import Alert, keyframe_key_for

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = REPO_ROOT / "contracts"

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32 + b"\xff\xd9"
DETECTED_AT = datetime(2026, 11, 20, 22, 14, 3, tzinfo=UTC)
RECEIVED_AT = datetime(2026, 11, 20, 22, 14, 4, tzinfo=UTC)


class FixedClock:
    def __init__(self, now: datetime = RECEIVED_AT) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


def an_alert(**overrides: Any) -> Alert:
    event_id: UUID = overrides.pop("event_id", uuid4())
    site = overrides.get("site", "parking-nord")
    alert = Alert(
        event_id=event_id,
        site=site,
        hub_node="hub-1",
        event_type="loitering",
        severity="suspect",
        score=35,
        reasons=("loitering_near_car", "night"),
        cameras=("cam-01", "cam-02"),
        track_ids=(12,),
        zone="zone-b",
        detected_at=DETECTED_AT,
        received_at=RECEIVED_AT,
        keyframe_keys=(keyframe_key_for(site, event_id, 0),),
        clip_available=False,
    )
    return replace(alert, **overrides)


def a_new_alert(**overrides: Any) -> NewAlert:
    defaults: dict[str, Any] = {
        "event_id": uuid4(),
        "site": "parking-nord",
        "hub_node": "hub-1",
        "event_type": "loitering",
        "severity": "suspect",
        "score": 35,
        "reasons": ["loitering_near_car", "night"],
        "cameras": ["cam-01", "cam-02"],
        "track_ids": [12],
        "zone": "zone-b",
        "detected_at": DETECTED_AT,
        "keyframes": [JPEG],
        "clip_available": False,
    }
    return NewAlert(**(defaults | overrides))


def an_event_payload(**overrides: Any) -> dict[str, Any]:
    """Alerte JSON telle que publiée par le fog-hub (contracts/alert-event.schema.json)."""
    payload: dict[str, Any] = {
        "schema_version": 2,
        "event_id": str(uuid4()),
        "site": "parking-nord",
        "hub_node": "hub-1",
        "event_type": "loitering",
        "severity": "suspect",
        "score": 35,
        "reasons": ["loitering_near_car", "night"],
        "cameras": ["cam-01", "cam-02"],
        "track_ids": [12],
        "zone": "zone-b",
        "detected_at": "2026-11-20T22:14:03Z",
        "keyframes_jpeg_base64": [base64.b64encode(JPEG).decode()],
        "clip_available": False,
    }
    return payload | overrides


def contract_example() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (CONTRACTS / "examples" / "alert-event.valid.json").read_text(encoding="utf-8")
    )
    return data
