"""Traduction de l'événement du contrat (contracts/alert-event.schema.json) vers le cas d'usage.

Partagé par les deux entrées : l'abonné MQTT et POST /alerts.
"""

import base64
import binascii
import time
from datetime import UTC
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator

from alerts_api.application.ingest_alert import IngestAlert, IngestResult, NewAlert
from alerts_api.metrics import Metrics

IDENTIFIER_PATTERN = r"^[a-z0-9][a-z0-9-]{0,62}$"
MAX_PHOTO_BASE64_CHARS = 204_800

Identifier = Annotated[str, Field(pattern=IDENTIFIER_PATTERN)]
Coordinate = Annotated[int, Field(ge=0)]


class AlertEventIn(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "example": {
                "schema_version": 1,
                "event_id": "7b0f6f0e-5f5b-4f0e-9a3e-1c2d3e4f5a6b",
                "site": "parking-nord",
                "camera_id": "cam-01",
                "fog_node": "fog-1",
                "label": "person",
                "confidence": 0.87,
                "bbox": [120, 80, 340, 460],
                "detected_at": "2026-11-01T12:25:03Z",
                "photo_jpeg_base64": "/9j/4AAQSkZJRg...",
            }
        },
    )

    schema_version: Literal[1]
    event_id: UUID
    site: Identifier
    camera_id: Identifier
    fog_node: Identifier
    label: Literal["person", "car", "truck", "motorcycle", "bus"]
    confidence: float = Field(ge=0, le=1)
    bbox: list[Coordinate] = Field(min_length=4, max_length=4)
    detected_at: AwareDatetime
    photo_jpeg_base64: str = Field(min_length=4, max_length=MAX_PHOTO_BASE64_CHARS)

    @field_validator("photo_jpeg_base64")
    @classmethod
    def _must_be_base64(cls, value: str) -> str:
        try:
            base64.b64decode(value, validate=True)
        except binascii.Error as exc:
            raise ValueError("photo_jpeg_base64 is not valid base64") from exc
        return value

    def to_new_alert(self) -> NewAlert:
        return NewAlert(
            event_id=self.event_id,
            site=self.site,
            camera_id=self.camera_id,
            fog_node=self.fog_node,
            label=self.label,
            confidence=self.confidence,
            bbox=list(self.bbox),
            detected_at=self.detected_at.astimezone(UTC),
            photo=base64.b64decode(self.photo_jpeg_base64),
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
    metrics.record_outcome(source, result.outcome)
    return result
