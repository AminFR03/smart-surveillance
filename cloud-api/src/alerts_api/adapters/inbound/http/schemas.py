from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel

from alerts_api.domain.alert import Alert


class AlertOut(BaseModel):
    event_id: UUID
    site: str
    hub_node: str
    event_type: str
    severity: str
    score: int
    reasons: list[str]
    cameras: list[str]
    track_ids: list[int]
    zone: str | None
    detected_at: datetime
    received_at: datetime
    keyframe_urls: list[str]
    clip_available: bool

    @classmethod
    def from_alert(cls, alert: Alert) -> "AlertOut":
        return cls(
            event_id=alert.event_id,
            site=alert.site,
            hub_node=alert.hub_node,
            event_type=alert.event_type,
            severity=alert.severity,
            score=alert.score,
            reasons=list(alert.reasons),
            cameras=list(alert.cameras),
            track_ids=list(alert.track_ids),
            zone=alert.zone,
            detected_at=alert.detected_at,
            received_at=alert.received_at,
            keyframe_urls=[
                f"/alerts/{alert.event_id}/keyframes/{index}"
                for index in range(len(alert.keyframe_keys))
            ],
            clip_available=alert.clip_available,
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
