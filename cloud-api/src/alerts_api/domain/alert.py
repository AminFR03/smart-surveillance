import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID

from alerts_api.domain.errors import InvalidAlert

ALLOWED_LABELS: frozenset[str] = frozenset({"person", "car", "truck", "motorcycle", "bus"})
MAX_PHOTO_BYTES = 150 * 1024
JPEG_MAGIC = b"\xff\xd8\xff"

_IDENTIFIER = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")


@dataclass(frozen=True)
class BoundingBox:
    x1: int
    y1: int
    x2: int
    y2: int

    def __post_init__(self) -> None:
        if min(self.x1, self.y1, self.x2, self.y2) < 0:
            raise InvalidAlert("bbox coordinates must be non-negative")
        if self.x1 >= self.x2 or self.y1 >= self.y2:
            raise InvalidAlert("bbox must satisfy x1 < x2 and y1 < y2")

    @classmethod
    def from_list(cls, values: list[int] | tuple[int, ...]) -> "BoundingBox":
        if len(values) != 4:
            raise InvalidAlert("bbox must have exactly 4 values")
        return cls(*values)

    def as_list(self) -> list[int]:
        return [self.x1, self.y1, self.x2, self.y2]


@dataclass(frozen=True)
class Alert:
    """Une détection confirmée par un nœud fog. `event_id` est aussi son identifiant."""

    event_id: UUID
    site: str
    camera_id: str
    fog_node: str
    label: str
    confidence: float
    bbox: BoundingBox
    detected_at: datetime
    photo_key: str
    received_at: datetime

    def __post_init__(self) -> None:
        for field_name in ("site", "camera_id", "fog_node"):
            value = getattr(self, field_name)
            if not _IDENTIFIER.match(value):
                raise InvalidAlert(f"{field_name} must match {_IDENTIFIER.pattern}: {value!r}")
        if self.label not in ALLOWED_LABELS:
            raise InvalidAlert(f"label {self.label!r} is not one of {sorted(ALLOWED_LABELS)}")
        if not 0.0 <= self.confidence <= 1.0:
            raise InvalidAlert(f"confidence must be between 0 and 1: {self.confidence}")
        _require_utc(self.detected_at, "detected_at")
        _require_utc(self.received_at, "received_at")
        if not self.photo_key:
            raise InvalidAlert("photo_key must not be empty")


def photo_key_for(site: str, camera_id: str, event_id: UUID) -> str:
    return f"{site}/{camera_id}/{event_id}.jpg"


def validate_photo(photo: bytes) -> None:
    if not photo.startswith(JPEG_MAGIC):
        raise InvalidAlert("photo must be a JPEG image")
    if len(photo) > MAX_PHOTO_BYTES:
        raise InvalidAlert(f"photo is {len(photo)} bytes, maximum is {MAX_PHOTO_BYTES}")


def _require_utc(value: datetime, field_name: str) -> None:
    if value.utcoffset() != timedelta(0):
        raise InvalidAlert(f"{field_name} must be a UTC datetime")
