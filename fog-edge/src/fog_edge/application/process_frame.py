"""Main use case for processing a single video frame."""

import time
from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence

from fog_edge.domain.detection import Frame, Track
from fog_edge.domain.ports import (
    CandidatePublisher,
    LocalAlarm,
    MetricsCollector,
    PoseEstimator,
    Tracker,
    TrackPublisher,
)
from fog_edge.domain.ring_buffer import RingBuffer
from fog_edge.domain.trigger import PoseTrigger
from fog_edge.domain.zones import ZoneChecker


@dataclass
class ProcessFrameUseCase:
    """Orchestrates per-frame detection, tracking, streaming, and pose trigger."""

    camera_id: str
    tracker: Tracker
    track_publisher: TrackPublisher
    candidate_publisher: CandidatePublisher
    pose_estimator: Optional[PoseEstimator]  # None quand POSE_ENABLED=false
    ring_buffer: RingBuffer
    pose_trigger: PoseTrigger
    zone_checker: ZoneChecker
    local_alarm: LocalAlarm
    metrics: MetricsCollector
    run_pose_use_case: Any = None  # Injected or initialized
    jpeg_encoder: Optional[Callable[[Frame], bytes]] = None

    def execute(self, frame: Frame) -> Sequence[Track]:
        """Processes one video frame through the edge pipeline."""
        t_start = time.perf_counter()

        # 1. Update tracker -> obtain persistent tracks
        tracks = self.tracker.update(frame)

        # 2. Store frame in ring buffer (compressed JPEG)
        if self.jpeg_encoder is not None:
            jpeg_bytes = self.jpeg_encoder(frame)
        else:
            # Fallback or fake in tests
            jpeg_bytes = b"fake_jpeg"
        self.ring_buffer.push(
            timestamp=frame.timestamp,
            jpeg_bytes=jpeg_bytes,
            frame_index=frame.frame_index,
        )

        # 3. Publish tracks to hub over MQTT (QoS 0)
        self.track_publisher.publish_tracks(
            camera_id=self.camera_id,
            frame_ts=frame.timestamp,
            tracks=tracks,
        )

        # 4. Record telemetry
        inference_ms = (time.perf_counter() - t_start) * 1000.0
        self.metrics.record_frame(
            inference_ms=inference_ms,
            active_tracks=len(tracks),
        )

        # 5. Check trigger for pose estimation
        should_run_pose, relevant_ids, completed_sessions = (
            self.pose_trigger.should_run_pose(
                tracks=tracks,
                now=frame.timestamp,
            )
        )

        # 6. Execute pose use case if active or completed sessions exist
        if (
            should_run_pose or completed_sessions
        ) and self.run_pose_use_case is not None:
            self.run_pose_use_case.execute(
                frame=frame,
                tracks=tracks,
                relevant_track_ids=relevant_ids,
                completed_sessions=completed_sessions,
            )

        return tracks
