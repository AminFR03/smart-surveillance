import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from alerts_api.domain.errors import InvalidAlert

EVENT_TYPES: frozenset[str] = frozenset({"loitering", "intrusion", "violence", "vehicle_theft"})
SEVERITIES: frozenset[str] = frozenset({"info", "suspect", "critical"})
# Codes fixes des règles du hub (docs/rules.md).
BONUS_REASONS: frozenset[str] = frozenset({"night", "multi_camera"})
REASONS: frozenset[str] = BONUS_REASONS | {
    "loitering_near_car",
    "vehicle_tour",
    "restricted_zone",
    "vehicle_intrusion",
    "vehicle_theft",
    "fight",
    "person_down",
    "vehicle_impact",
}
SUSPECT_FROM_SCORE = 30
CRITICAL_FROM_SCORE = 60
MAX_KEYFRAMES = 3
MAX_PHOTO_BYTES = 150 * 1024
JPEG_MAGIC = b"\xff\xd8\xff"

_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


def severity_for(score: int) -> str:
    if score >= CRITICAL_FROM_SCORE:
        return "critical"
    if score >= SUSPECT_FROM_SCORE:
        return "suspect"
    return "info"


@dataclass(frozen=True)
class Alert:
    """Une alerte finale du fog-hub. `event_id` est aussi son identifiant ; elle n'est jamais
    modifiée après réception."""

    event_id: UUID
    site: str
    hub_node: str
    event_type: str
    severity: str
    score: int
    reasons: tuple[str, ...]
    cameras: tuple[str, ...]
    track_ids: tuple[int, ...]
    zone: str | None
    detected_at: datetime
    received_at: datetime
    keyframe_keys: tuple[str, ...]
    clip_available: bool

    def __post_init__(self) -> None:
        for field_name in ("site", "hub_node"):
            _require_identifier(getattr(self, field_name), field_name)
        if self.zone is not None:
            _require_identifier(self.zone, "zone")
        if self.event_type not in EVENT_TYPES:
            raise InvalidAlert(
                f"event_type {self.event_type!r} is not one of {sorted(EVENT_TYPES)}"
            )
        if not 0 <= self.score <= 100:
            raise InvalidAlert(f"score must be between 0 and 100: {self.score}")
        if self.severity != severity_for(self.score):
            raise InvalidAlert(
                f"severity {self.severity!r} does not match score {self.score} "
                f"(expected {severity_for(self.score)!r})"
            )
        self._check_reasons()
        _require_unique_non_empty(self.cameras, "cameras")
        for camera in self.cameras:
            _require_identifier(camera, "cameras")
        if len(set(self.track_ids)) != len(self.track_ids) or min(self.track_ids, default=0) < 0:
            raise InvalidAlert("track_ids must be unique non-negative integers")
        _require_utc(self.detected_at, "detected_at")
        _require_utc(self.received_at, "received_at")
        if not 1 <= len(self.keyframe_keys) <= MAX_KEYFRAMES or not all(self.keyframe_keys):
            raise InvalidAlert(f"an alert needs 1 to {MAX_KEYFRAMES} keyframe keys")

    def _check_reasons(self) -> None:
        _require_unique_non_empty(self.reasons, "reasons")
        unknown = set(self.reasons) - REASONS
        if unknown:
            raise InvalidAlert(f"unknown reasons {sorted(unknown)}, expected {sorted(REASONS)}")
        if set(self.reasons) <= BONUS_REASONS:
            raise InvalidAlert(
                f"reasons {sorted(BONUS_REASONS)} are bonuses and never enough alone"
            )


def keyframe_key_for(site: str, event_id: UUID, index: int) -> str:
    return f"{site}/{event_id}/keyframe-{index}.jpg"


def validate_photo(photo: bytes) -> None:
    if not photo.startswith(JPEG_MAGIC):
        raise InvalidAlert("keyframe must be a JPEG image")
    if len(photo) > MAX_PHOTO_BYTES:
        raise InvalidAlert(f"keyframe is {len(photo)} bytes, maximum is {MAX_PHOTO_BYTES}")


def _require_identifier(value: str, field_name: str) -> None:
    if not _IDENTIFIER.match(value):
        raise InvalidAlert(f"{field_name} must match {_IDENTIFIER.pattern}: {value!r}")


def _require_unique_non_empty(values: tuple[object, ...], field_name: str) -> None:
    if not values or len(set(values)) != len(values):
        raise InvalidAlert(f"{field_name} must be a non-empty list without duplicates")


def _require_utc(value: datetime, field_name: str) -> None:
    if value.utcoffset() != timedelta(0):
        raise InvalidAlert(f"{field_name} must be a UTC datetime")
