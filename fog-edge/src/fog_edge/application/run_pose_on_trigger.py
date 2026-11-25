"""Application use case for conditional pose estimation and candidate event emission."""

import base64
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional, Sequence

from fog_edge.domain.candidate_event import CandidateEvent, CandidateType
from fog_edge.domain.detection import Frame, Pose, Track
from fog_edge.domain.ports import (
    CandidatePublisher,
    LocalAlarm,
    MetricsCollector,
    PoseEstimator,
)
from fog_edge.domain.pose_features import PoseFeatureTracker
from fog_edge.domain.proximity import distance_ratio
from fog_edge.domain.ring_buffer import RingBuffer
from fog_edge.domain.trigger import TriggerSession


@dataclass
class RunPoseOnTriggerUseCase:
    """Executes pose estimation on flagged tracks and produces candidate events."""

    camera_id: str
    pose_estimator: PoseEstimator
    candidate_publisher: CandidatePublisher
    local_alarm: LocalAlarm
    ring_buffer: RingBuffer
    metrics: MetricsCollector
    feature_tracker: PoseFeatureTracker = field(
        default_factory=lambda: PoseFeatureTracker(window_s=3.0)
    )
    keyframe_extractor: Optional[Callable[[list[bytes]], list[str]]] = None

    def execute(
        self,
        frame: Frame,
        tracks: Sequence[Track],
        relevant_track_ids: list[int],
        completed_sessions: list[TriggerSession],
    ) -> list[CandidateEvent]:
        """Runs pose on active tracks and publishes CandidateEvent for finished sessions."""
        now = frame.timestamp
        generated_events: list[CandidateEvent] = []

        # 1. Run pose on relevant person tracks if any
        if relevant_track_ids:
            relevant_tracks = [t for t in tracks if t.track_id in relevant_track_ids]
            poses: dict[int, Pose] = self.pose_estimator.estimate(
                frame, relevant_tracks
            )
            # Update feature tracker
            for t in relevant_tracks:
                pose = poses.get(t.track_id)
                self.feature_tracker.update(t.track_id, t.bbox, now, pose)
            self.metrics.record_pose_active_seconds(0.2)  # approx ~1 frame at 5 FPS

        # 2. Process completed trigger sessions
        for session in completed_sessions:
            event = self._build_candidate_from_session(session, tracks, now)
            if event is not None:
                # Immediate local alarm on high-severity candidate types (person_down or fast_arms)
                if event.type in ("person_down", "fast_arms"):
                    self.local_alarm.trigger(
                        f"Alerte locale immédiate : candidat {event.type} sur tracks {event.track_ids}"
                    )

                # Publish to hub (QoS 1)
                self.candidate_publisher.publish_candidate(event)
                self.metrics.record_candidate(event.type)
                generated_events.append(event)

        # 3. Clean up disappeared tracks
        active_ids = {t.track_id for t in tracks}
        self.feature_tracker.prune_lost_tracks(active_ids)

        return generated_events

    def _build_candidate_from_session(
        self, session: TriggerSession, current_tracks: Sequence[Track], now: datetime
    ) -> Optional[CandidateEvent]:
        """Synthesizes features and keyframes into a CandidateEvent."""
        tids = session.track_ids
        if not tids:
            return None

        # Find track instances
        track_map = {t.track_id: t for t in current_tracks}
        track_a = track_map.get(tids[0])
        track_b = track_map.get(tids[1]) if len(tids) > 1 else None

        if track_a is None:
            # Track might have disappeared, dummy fallback for feature calculation
            return None

        dist = distance_ratio(track_a, track_b) if track_b is not None else 999.0
        features = self.feature_tracker.compute_features_for_pair(
            track_a=track_a,
            track_b=track_b if track_b is not None else track_a,
            now=now,
            dist_ratio=dist,
        )

        # Classify candidate type
        cand_type: CandidateType = "close_contact"
        if features.is_person_down:
            cand_type = "person_down"
        elif features.wrist_speed_max >= 2.0:
            cand_type = "fast_arms"
        elif session.trigger_reason == "vehicle_impact":
            cand_type = "vehicle_impact"
        elif features.min_distance_ratio < 1.0:
            cand_type = "close_contact"

        # Extract 1 to 3 keyframes from ring buffer
        keyframes_b64: list[str] = []
        if self.keyframe_extractor is not None:
            raw_frames = [
                f.jpeg_bytes
                for f in self.ring_buffer.get_last_n_seconds(
                    (now - session.start_time).total_seconds(), now
                )
            ]
            keyframes_b64 = self.keyframe_extractor(raw_frames)
        else:
            # Default: take first and last frame from ring buffer
            buffered = self.ring_buffer.get_last_n_seconds(3.0)
            if buffered:
                # First frame
                keyframes_b64.append(
                    base64.b64encode(buffered[0].jpeg_bytes).decode("ascii")
                )
                if len(buffered) > 1:
                    # Last frame
                    keyframes_b64.append(
                        base64.b64encode(buffered[-1].jpeg_bytes).decode("ascii")
                    )

        event = CandidateEvent(
            camera_id=self.camera_id,
            type=cand_type,
            track_ids=tids,
            frame_ts=now,
            window_s=round((now - session.start_time).total_seconds(), 2),
            features=features.to_dict(),
            keyframes_jpeg_base64=keyframes_b64[:3],
        )

        return event
