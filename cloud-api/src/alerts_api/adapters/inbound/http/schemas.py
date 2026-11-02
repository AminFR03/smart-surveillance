from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from alerts_api.domain.alert import Alert


class AlertOut(BaseModel):
    event_id: UUID
    site: str
    camera_id: str
    fog_node: str
    label: str
    confidence: float
    bbox: list[int]
    detected_at: datetime
    received_at: datetime
    photo_url: str

    @classmethod
    def from_alert(cls, alert: Alert) -> "AlertOut":
        return cls(
            event_id=alert.event_id,
            site=alert.site,
            camera_id=alert.camera_id,
            fog_node=alert.fog_node,
            label=alert.label,
            confidence=alert.confidence,
            bbox=alert.bbox.as_list(),
            detected_at=alert.detected_at,
            received_at=alert.received_at,
            photo_url=f"/alerts/{alert.event_id}/photo",
        )


class AlertListOut(BaseModel):
    items: list[AlertOut]
    total: int
    limit: int
    offset: int


class IngestOut(BaseModel):
    event_id: UUID
    status: Literal["stored", "duplicate"]


class HealthOut(BaseModel):
    status: Literal["ok"]


class ErrorOut(BaseModel):
    detail: str
