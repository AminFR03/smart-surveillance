"""Traduction de l'événement du contrat (contracts/alert-event.schema.json) vers le cas d'usage.

Partagé par les deux entrées : l'abonné MQTT et POST /alerts. Les règles qui croisent plusieurs
champs (gravité cohérente avec le score, raisons bonus seules, doublons) sont vérifiées par le
domaine : elles renvoient aussi 422 / REJECTED.
"""

import base64
import binascii
import time
from datetime import UTC
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, field_validator

from alerts_api.application.ingest_alert import IngestAlert, IngestResult, NewAlert
from alerts_api.metrics import Metrics

IDENTIFIER_PATTERN = r"^[a-z0-9][a-z0-9-]{0,62}$"
MAX_PHOTO_BASE64_CHARS = 204_800

Identifier = Annotated[str, Field(pattern=IDENTIFIER_PATTERN)]
JpegBase64 = Annotated[str, Field(min_length=4, max_length=MAX_PHOTO_BASE64_CHARS)]
Reason = Literal[
    "loitering_near_car",
    "vehicle_tour",
    "restricted_zone",
    "vehicle_intrusion",
    "vehicle_theft",
    "fight",
    "person_down",
    "vehicle_impact",
    "night",
    "multi_camera",
]


class AlertEventIn(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "schema_version": 2,
                "event_id": "7b0f6f0e-5f5b-4f0e-9a3e-1c2d3e4f5a6b",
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
                "keyframes_jpeg_base64": ["/9j/4AAQSkZJRg..."],
                "clip_available": False,
            }
        },
    )

    schema_version: Literal[2]
    event_id: UUID
    site: Identifier
    hub_node: Identifier
    event_type: Literal["loitering", "intrusion", "violence", "vehicle_theft"]
    severity: Literal["info", "suspect", "critical"]
    score: int = Field(ge=0, le=100)
    reasons: list[Reason] = Field(min_length=1)
    cameras: list[Identifier] = Field(min_length=1)
    track_ids: list[Annotated[int, Field(ge=0)]]
    zone: Identifier | None
    detected_at: AwareDatetime
    keyframes_jpeg_base64: list[JpegBase64] = Field(min_length=1, max_length=3)
    clip_available: StrictBool

    @field_validator("keyframes_jpeg_base64")
    @classmethod
    def _must_be_base64(cls, values: list[str]) -> list[str]:
        for value in values:
            try:
                base64.b64decode(value, validate=True)
            except binascii.Error as exc:
                raise ValueError("keyframes_jpeg_base64 must contain valid base64") from exc
        return values

    def to_new_alert(self) -> NewAlert:
        return NewAlert(
            event_id=self.event_id,
            site=self.site,
            hub_node=self.hub_node,
            event_type=self.event_type,
            severity=self.severity,
            score=self.score,
            reasons=list(self.reasons),
            cameras=list(self.cameras),
            track_ids=list(self.track_ids),
            zone=self.zone,
            detected_at=self.detected_at.astimezone(UTC),
            keyframes=[base64.b64decode(value) for value in self.keyframes_jpeg_base64],
            clip_available=self.clip_available,
        )


def ingest_event(
    event: AlertEventIn, ingest: IngestAlert, metrics: Metrics, source: str
) -> IngestResult:
    """Appelle le cas d'usage en mesurant sa durée et son résultat."""
    started = time.perf_counter()
    try:
        result = ingest(event.to_new_alert())
    finally:
        metrics.ingest_seconds.labels(source=source).observe(time.perf_counter() - started)
    metrics.record_outcome(source, result.outcome, event.event_type, event.severity)
    return result
