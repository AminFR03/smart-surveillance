"""Domain entities for fog-hub: track state, scoring, and alert types."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

Severity = Literal["info", "suspect", "critical"]
EventType = Literal["loitering", "intrusion", "violence", "vehicle_theft"]


@dataclass
class TrackSnapshot:
    """Instantaneous position and class of a tracked object."""
    track_id: int
    label: str
    bbox: list[float]  # [x1, y1, x2, y2] in pixels
    confidence: float
    camera_id: str
    captured_at: datetime


@dataclass
class TrackHistory:
    """Temporal history of a track for rule evaluation."""
    track_id: int
    label: str
    camera_id: str
    snapshots: list[TrackSnapshot] = field(default_factory=list)

    def add(self, snapshot: TrackSnapshot) -> None:
        self.snapshots.append(snapshot)

    @property
    def duration_seconds(self) -> float:
        if len(self.snapshots) < 2:
            return 0.0
        return (self.snapshots[-1].captured_at - self.snapshots[0].captured_at).total_seconds()

    @property
    def latest(self) -> TrackSnapshot | None:
        return self.snapshots[-1] if self.snapshots else None


def severity_from_score(score: int) -> Severity:
    """Maps integer score (0-100) to severity level per plan v2 Section 6.3."""
    if score >= 60:
        return "critical"
    elif score >= 30:
        return "suspect"
    else:
        return "info"

