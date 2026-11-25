"""Multi-camera track correlation (pure Python)."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional

from fog_hub.domain.track_state import TrackHistory


@dataclass
class CrossCameraMatch:
    """A person seen on multiple cameras within the correlation time window."""

    group_id: int
    track_ids_by_camera: dict[str, int] = field(default_factory=dict)
    first_seen: Optional[datetime] = None
    last_seen: Optional[datetime] = None


class MultiCameraCorrelator:
    """Re-identifies persons moving across cameras by position, timing, and dominant color.

    Per plan v2 §6.1: a person crossing from cam-01 → cam-02 (then cam-03)
    within 60 s earns +15 points (multi_camera reason).
    No face recognition: position + elapsed time + dominant color only.
    """

    def __init__(self, max_transit_seconds: float = 60.0) -> None:
        self.max_transit_seconds = max_transit_seconds
        self._groups: list[CrossCameraMatch] = []
        self._next_group_id = 1

    def update(
        self, histories: list[TrackHistory], now: datetime
    ) -> list[CrossCameraMatch]:
        """Attempts to correlate person tracks across cameras.

        Returns the list of cross-camera matches that are still active.
        """
        # Placeholder — full implementation in P1 sprint 3-4
        return self._groups

    def _prune_expired(self, now: datetime) -> None:
        cutoff = now - timedelta(seconds=self.max_transit_seconds)
        self._groups = [
            g for g in self._groups if g.last_seen is not None and g.last_seen >= cutoff
        ]
