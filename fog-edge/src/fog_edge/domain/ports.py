"""Ports (interfaces/protocols) for the hexagonal architecture of fog-edge."""

from datetime import datetime
from typing import Any, Iterator, Optional, Protocol, Sequence

from fog_edge.domain.detection import Frame, Pose, Track


class VideoSource(Protocol):
    """Source of video frames (file, webcam, or RTSP stream)."""

    def frames(self) -> Iterator[Frame]:
        """Yields frames in capture order with regulated frame rate."""
        ...


class Tracker(Protocol):
    """Multi-object detector and tracker maintaining identity over time."""

    def update(self, frame: Frame) -> Sequence[Track]:
        """Updates internal state and returns detected objects with persistent track_ids."""
        ...


class PoseEstimator(Protocol):
    """Human pose keypoint estimator."""

    def estimate(self, frame: Frame, tracks: Sequence[Track]) -> dict[int, Pose]:
        """Estimates 17 keypoint poses for relevant person tracks.

        Returns mapping: track_id -> Pose
        """
        ...


class TrackPublisher(Protocol):
    """Publishes continuous track events to local broker (QoS 0)."""

    def publish_tracks(
        self,
        camera_id: str,
        frame_ts: datetime,
        tracks: Sequence[Track],
        lost_ids_hint: Optional[list[int]] = None,
    ) -> None: ...


class CandidatePublisher(Protocol):
    """Publishes candidate suspicious events to local broker (QoS 1)."""

    def publish_candidate(self, event: Any) -> None: ...


class ClipExporter(Protocol):
    """Extracts and writes video clip from buffered frames."""

    def export(self, frames: Sequence[Any], out_path: str) -> str:
        """Encodes frames to MP4 H.264 file and returns written file path."""
        ...


class LocalAlarm(Protocol):
    """Immediate physical local alarm (console, buzzer GPIO, or visual display)."""

    def trigger(self, reason: str) -> None:
        """Triggers alarm without waiting for hub or cloud acknowledgment."""
        ...


class MetricsCollector(Protocol):
    """Prometheus telemetry collector for edge node observability."""

    def record_frame(self, inference_ms: float, active_tracks: int) -> None: ...

    def record_candidate(self, candidate_type: str) -> None: ...

    def update_fps(self, fps: float) -> None: ...

    def set_mqtt_connected(self, connected: bool) -> None: ...

    def set_source_up(self, up: bool) -> None: ...

    def set_outbox_size(self, size: int) -> None: ...

    def record_pose_active_seconds(self, duration_s: float) -> None: ...


class FrameDisplay(Protocol):
    """Optional on-screen view of a camera (simulation, debugging)."""

    def show(self, frame: Frame, tracks: Sequence[Track], fps: float) -> bool:
        """Returns False when the operator asks to stop the camera."""
        ...

    def close(self) -> None: ...


class StartBarrier(Protocol):
    """Lets several cameras start their video at the same moment."""

    def wait(self, timeout: Optional[float] = None) -> int: ...

    def abort(self) -> None: ...


class OutboxStorage(Protocol):
    """Persistent storage for critical messages when broker is unreachable."""

    def save(self, topic: str, payload: dict[str, Any], qos: int = 1) -> int: ...

    def get_pending(self, limit: int = 100) -> list[Any]: ...

    def mark_sent(self, message_id: int) -> None: ...

    def count_pending(self) -> int: ...
