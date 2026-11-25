"""Contrat alert-event v2 : l'exemple officiel et les alertes du hub respectent le schéma."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker

from fog_hub.application.raise_alert import AlertDispatcher, NightHours
from fog_hub.domain.track_state import Detection

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"
VALIDATOR = Draft202012Validator(
    json.loads((CONTRACTS / "alert-event.schema.json").read_text(encoding="utf-8")),
    format_checker=FormatChecker(),
)


class _Publisher:
    def __init__(self) -> None:
        self.sent: list[dict[str, Any]] = []

    def is_connected(self) -> bool:
        return True

    def publish_alert(self, alert: dict[str, Any]) -> None:
        self.sent.append(alert)


class _Outbox:
    def save(self, topic: str, payload: dict[str, Any], qos: int = 1) -> int:
        return 1

    def get_pending(self, limit: int = 100) -> list[Any]:
        return []

    def mark_sent(self, message_id: int) -> None:
        pass

    def count_pending(self) -> int:
        return 0


class _NoSnapshots:
    def keyframes(self, camera_ids: Any) -> list[str]:
        return []


def test_the_official_example_is_valid() -> None:
    example = json.loads(
        (CONTRACTS / "examples" / "alert-event.valid.json").read_text(encoding="utf-8")
    )

    VALIDATOR.validate(example)


def test_every_kind_of_hub_alert_is_valid() -> None:
    publisher = _Publisher()
    dispatcher = AlertDispatcher(
        site="parking-nord",
        hub_node="hub-1",
        publisher=publisher,
        outbox=_Outbox(),
        keyframes=_NoSnapshots(),
        night=NightHours(),
    )
    at = datetime(2026, 11, 20, 23, 0, tzinfo=timezone.utc)
    detections = [
        Detection("cam-01", "intrusion", ("restricted_zone",), (4,), "zone-a", at),
        Detection("cam-02", "loitering", ("loitering_near_car",), (5, 9), None, at),
        Detection("cam-03", "violence", ("fight", "person_down"), (6, 7), None, at),
    ]

    for detection in detections:
        dispatcher.handle(detection)

    assert len(publisher.sent) == 3
    for alert in publisher.sent:
        VALIDATOR.validate(alert)
