"""Fake in-memory adapters for unit testing without external dependencies."""

from datetime import datetime, timezone
from typing import Any, Iterator, Optional, Sequence
from fog_edge.domain.candidate_event import CandidateEvent
from fog_edge.domain.detection import BBox, Frame, KeyPoint, Pose, Track
from fog_edge.domain.ports import (
    CandidatePublisher,
    ClipExporter,
    LocalAlarm,
    MetricsCollector,
    OutboxStorage,
    PoseEstimator,
    Tracker,
    TrackPublisher,
    VideoSource,
)


class FakeVideoSource:
    """Yields a predefined list of test frames."""

    def __init__(self, frames: Optional[list[Frame]] = None, count: int = 5) -> None:
        if frames is not None:
            self._frames = frames
        else:
            self._frames = [
                Frame(image=None, timestamp=datetime.now(timezone.utc), frame_index=i)
                for i in range(count)
            ]

    def frames(self) -> Iterator[Frame]:
        for f in self._frames:
            yield f


class FakeTracker:
    """Returns scripted tracks per frame index."""

    def __init__(self, tracks_sequence: Optional[list[list[Track]]] = None) -> None:
        self.tracks_sequence = tracks_sequence or []
        self._call_count = 0

    def update(self, frame: Frame) -> Sequence[Track]:
        if self._call_count < len(self.tracks_sequence):
            res = self.tracks_sequence[self._call_count]
        else:
            res = []
        self._call_count += 1
        return res


def create_dummy_pose(track_id: int, shoulder_y: float = 100.0, hip_y: float = 200.0) -> Pose:
    """Helper creating a valid 17-keypoint synthetic pose."""
    kps = tuple(
        KeyPoint(x=150.0 + i, y=shoulder_y if i in (5, 6) else (hip_y if i in (11, 12) else 150.0), confidence=0.9)
        for i in range(17)
    )
    return Pose(keypoints=kps, track_id=track_id)


class FakePoseEstimator:
    """Returns predefined poses or synthetic valid poses for test tracks."""

    def __init__(self, poses_map: Optional[dict[int, Pose]] = None) -> None:
        self.poses_map = poses_map or {}

    def estimate(self, frame: Frame, tracks: Sequence[Track]) -> dict[int, Pose]:
        res = {}
        for t in tracks:
            if t.track_id in self.poses_map:
                res[t.track_id] = self.poses_map[t.track_id]
            else:
                res[t.track_id] = create_dummy_pose(t.track_id)
        return res


class InMemoryTrackPublisher:
    """Stores published track payloads for test assertions."""

    def __init__(self) -> None:
        self.published: list[dict[str, Any]] = []

    def publish_tracks(
        self,
        camera_id: str,
        frame_ts: datetime,
        tracks: Sequence[Track],
        lost_ids_hint: Optional[list[int]] = None
    ) -> None:
        self.published.append({
            "schema_version": 1,
            "camera_id": camera_id,
            "frame_ts": frame_ts.isoformat(),
            "tracks": [t.to_dict() for t in tracks],
            "lost_ids_hint": lost_ids_hint or [],
        })


class InMemoryCandidatePublisher:
    """Stores published candidate events for test assertions."""

    def __init__(self) -> None:
        self.published: list[CandidateEvent | dict[str, Any]] = []

    def publish_candidate(self, event: CandidateEvent | dict[str, Any]) -> None:
        self.published.append(event)


class FakeClipExporter:
    """Simulates clip exporting without calling ffmpeg."""

    def __init__(self) -> None:
        self.exported_paths: list[str] = []

    def export(self, frames: Sequence[Any], out_path: str) -> str:
        self.exported_paths.append(out_path)
        return out_path


class FakeLocalAlarm:
    """Records alarm triggers."""

    def __init__(self) -> None:
        self.triggers: list[str] = []

    def trigger(self, reason: str) -> None:
        self.triggers.append(reason)


class FakeMetricsCollector:
    """Records metrics updates."""

    def __init__(self) -> None:
        self.frames_processed = 0
        self.active_tracks = 0
        self.candidates: list[str] = []
        self.fps = 0.0
        self.mqtt_connected = False
        self.source_up = False
        self.outbox_size = 0
        self.pose_active_seconds = 0.0

    def record_frame(self, inference_ms: float, active_tracks: int) -> None:
        self.frames_processed += 1
        self.active_tracks = active_tracks

    def record_candidate(self, candidate_type: str) -> None:
        self.candidates.append(candidate_type)

    def update_fps(self, fps: float) -> None:
        self.fps = fps

    def set_mqtt_connected(self, connected: bool) -> None:
        self.mqtt_connected = connected

    def set_source_up(self, up: bool) -> None:
        self.source_up = up

    def set_outbox_size(self, size: int) -> None:
        self.outbox_size = size

    def record_pose_active_seconds(self, duration_s: float) -> None:
        self.pose_active_seconds += duration_s


class InMemoryOutbox:
    """In-memory implementation of OutboxStorage."""

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []
        self._next_id = 1

    def save(self, topic: str, payload: dict[str, Any], qos: int = 1) -> int:
        mid = self._next_id
        self._next_id += 1
        self.messages.append({
            "id": mid,
            "topic": topic,
            "payload": payload,
            "sent": False,
        })
        return mid

    def get_pending(self, limit: int = 100) -> list[Any]:
        class PendingItem:
            def __init__(self, item: dict[str, Any]):
                self.id = item["id"]
                self.topic = item["topic"]
                self.payload = item["payload"]
        return [PendingItem(m) for m in self.messages if not m["sent"]][:limit]

    def mark_sent(self, message_id: int) -> None:
        for m in self.messages:
            if m["id"] == message_id:
                m["sent"] = True

    def count_pending(self) -> int:
        return sum(1 for m in self.messages if not m["sent"])

