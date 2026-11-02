"""Données de test partagées : valeurs valides par défaut, à surcharger champ par champ."""

import base64
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from alerts_api.application.ingest_alert import NewAlert
from alerts_api.domain.alert import Alert, BoundingBox, photo_key_for

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = REPO_ROOT / "contracts"

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 32 + b"\xff\xd9"
DETECTED_AT = datetime(2026, 11, 1, 12, 25, 3, tzinfo=UTC)
RECEIVED_AT = datetime(2026, 11, 1, 12, 25, 4, tzinfo=UTC)


class FixedClock:
    def __init__(self, now: datetime = RECEIVED_AT) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


def an_alert(**overrides: Any) -> Alert:
    event_id: UUID = overrides.pop("event_id", uuid4())
    site = overrides.get("site", "parking-nord")
    camera_id = overrides.get("camera_id", "cam-01")
    alert = Alert(
        event_id=event_id,
        site=site,
        camera_id=camera_id,
        fog_node="fog-1",
        label="person",
        confidence=0.87,
        bbox=BoundingBox(120, 80, 340, 460),
        detected_at=DETECTED_AT,
        photo_key=photo_key_for(site, camera_id, event_id),
        received_at=RECEIVED_AT,
    )
    return replace(alert, **overrides)


def a_new_alert(**overrides: Any) -> NewAlert:
    defaults: dict[str, Any] = {
        "event_id": uuid4(),
        "site": "parking-nord",
        "camera_id": "cam-01",
        "fog_node": "fog-1",
        "label": "person",
        "confidence": 0.87,
        "bbox": [120, 80, 340, 460],
        "detected_at": DETECTED_AT,
        "photo": JPEG,
    }
    return NewAlert(**(defaults | overrides))


def an_event_payload(**overrides: Any) -> dict[str, Any]:
    """Événement JSON tel que publié par le fog (contracts/alert-event.schema.json)."""
    payload: dict[str, Any] = {
        "schema_version": 1,
        "event_id": str(uuid4()),
        "site": "parking-nord",
        "camera_id": "cam-01",
        "fog_node": "fog-1",
        "label": "person",
        "confidence": 0.87,
        "bbox": [120, 80, 340, 460],
        "detected_at": "2026-11-01T12:25:03Z",
        "photo_jpeg_base64": base64.b64encode(JPEG).decode(),
    }
    return payload | overrides


def contract_example() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(
        (CONTRACTS / "examples" / "alert-event.valid.json").read_text(encoding="utf-8")
    )
    return data
