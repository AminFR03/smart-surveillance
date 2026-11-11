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
        return (
            self.snapshots[-1].captured_at - self.snapshots[0].captured_at
        ).total_seconds()

    @property
    def latest(self) -> TrackSnapshot | None:
        return self.snapshots[-1] if self.snapshots else None


def foot_point(bbox: list[float]) -> tuple[float, float]:
    """Milieu du bas de la boîte : là où la personne touche le sol."""
    x1, _y1, x2, y2 = bbox
    return ((x1 + x2) / 2.0, y2)


def expand_box(bbox: list[float], margin: float) -> list[float]:
    """Agrandit la boîte de `margin` (0.30 = +30 %), répartis des deux côtés."""
    x1, y1, x2, y2 = bbox
    dx, dy = (x2 - x1) * margin / 2.0, (y2 - y1) * margin / 2.0
    return [x1 - dx, y1 - dy, x2 + dx, y2 + dy]


def boxes_touch(a: list[float], b: list[float]) -> bool:
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


@dataclass(frozen=True)
class Detection:
    """Ce qu'une règle a vu sur UNE caméra ; le hub en fait ensuite une alerte."""

    camera_id: str
    event_type: EventType
    reasons: tuple[str, ...]
    track_ids: tuple[int, ...]
    zone: str | None
    detected_at: datetime
    keyframes_jpeg_base64: tuple[str, ...] = ()


def severity_from_score(score: int) -> Severity:
    """Maps integer score (0-100) to severity level per plan v2 Section 6.3."""
    if score >= 60:
        return "critical"
    elif score >= 30:
        return "suspect"
    else:
        return "info"
