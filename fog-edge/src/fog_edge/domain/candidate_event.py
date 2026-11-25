"""Candidate suspicious event entity and domain validation (pure Python)."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

CandidateType = Literal["close_contact", "fast_arms", "person_down", "vehicle_impact"]


@dataclass
class CandidateEvent:
    """Pre-filtered suspicious candidate event published to fog-hub (QoS 1)."""

    camera_id: str
    type: CandidateType
    track_ids: list[int]
    features: dict[str, Any]
    candidate_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    frame_ts: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    window_s: float = 3.0
    keyframes_jpeg_base64: list[str] = field(default_factory=list)
    schema_version: int = 1

    def to_dict(self) -> dict[str, Any]:
        """Serializes domain event to schema-compliant dictionary."""
        # Ensure frame_ts is formatted with Z suffix
        ts_str = self.frame_ts.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"

        return {
            "schema_version": self.schema_version,
            "candidate_id": self.candidate_id,
            "camera_id": self.camera_id,
            "type": self.type,
            "track_ids": self.track_ids,
            "frame_ts": ts_str,
            "window_s": round(self.window_s, 2),
            "features": self.features,
            "keyframes_jpeg_base64": self.keyframes_jpeg_base64,
        }

    def validate(self) -> list[str]:
        """Performs domain-level validation against contract requirements."""
        errors = []
        if self.schema_version != 1:
            errors.append(f"Invalid schema_version: {self.schema_version}")
        if not self.camera_id:
            errors.append("camera_id cannot be empty")
        if self.type not in (
            "close_contact",
            "fast_arms",
            "person_down",
            "vehicle_impact",
        ):
            errors.append(f"Invalid candidate type: {self.type}")
        if not self.track_ids:
            errors.append("track_ids must contain at least 1 track ID")
        if self.window_s < 0:
            errors.append("window_s cannot be negative")

        # Check keyframe count and sizes
        if len(self.keyframes_jpeg_base64) > 3:
            errors.append(
                f"Maximum 3 keyframes allowed, got {len(self.keyframes_jpeg_base64)}"
            )
        for i, b64 in enumerate(self.keyframes_jpeg_base64):
            # Base64 string length to approximate byte size: len * 3/4
            approx_bytes = len(b64) * 0.75
            if approx_bytes > 150 * 1024:
                errors.append(
                    f"Keyframe #{i} exceeds 150 KB limit ({approx_bytes / 1024:.1f} KB)"
                )

        return errors
