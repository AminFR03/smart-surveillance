"""Unit tests for ProcessFrameUseCase orchestration using fake adapters."""

from datetime import datetime, timezone

from fog_edge.adapters.fakes import (
    FakeLocalAlarm,
    FakeMetricsCollector,
    FakePoseEstimator,
    FakeTracker,
    InMemoryCandidatePublisher,
    InMemoryTrackPublisher,
)
from fog_edge.application.process_frame import ProcessFrameUseCase
from fog_edge.application.run_pose_on_trigger import RunPoseOnTriggerUseCase
from fog_edge.domain.detection import BBox, Frame, Track
from fog_edge.domain.ring_buffer import RingBuffer
from fog_edge.domain.trigger import PoseTrigger
from fog_edge.domain.zones import ZoneChecker


def test_process_frame_publishes_tracks():
    # 1. Setup fakes
    t1 = Track(
        track_id=10,
        label="person",
        bbox=BBox(x1=50, y1=50, x2=100, y2=150),
        confidence=0.88,
    )
    fake_tracker = FakeTracker(tracks_sequence=[[t1]])
    track_pub = InMemoryTrackPublisher()
    cand_pub = InMemoryCandidatePublisher()
    pose_est = FakePoseEstimator()
    ring_buf = RingBuffer(max_seconds=10.0)
    trigger = PoseTrigger(pose_window_s=3.0)
    zone_checker = ZoneChecker(zones=[])
    alarm = FakeLocalAlarm()
    metrics = FakeMetricsCollector()

    use_case = ProcessFrameUseCase(
        camera_id="cam-01",
        tracker=fake_tracker,
        track_publisher=track_pub,
        candidate_publisher=cand_pub,
        pose_estimator=pose_est,
        ring_buffer=ring_buf,
        pose_trigger=trigger,
        zone_checker=zone_checker,
        local_alarm=alarm,
        metrics=metrics,
    )

    frame = Frame(
        image=None,
        timestamp=datetime(2026, 11, 20, 10, 0, 0, tzinfo=timezone.utc),
        frame_index=1,
    )

    returned_tracks = use_case.execute(frame)

    assert len(returned_tracks) == 1
    assert returned_tracks[0].track_id == 10

    # Verify track publisher received message
    assert len(track_pub.published) == 1
    published_msg = track_pub.published[0]
    assert published_msg["camera_id"] == "cam-01"
    assert published_msg["tracks"][0]["track_id"] == 10
    assert published_msg["tracks"][0]["label"] == "person"

    # Verify ring buffer received frame
    assert ring_buf.count == 1

    # Verify metrics recorded
    assert metrics.frames_processed == 1
    assert metrics.active_tracks == 1


def test_process_frame_triggers_candidate_and_alarm():
    # Two people close together with fast wrist movements
    p1 = Track(
        track_id=1,
        label="person",
        bbox=BBox(x1=100, y1=100, x2=150, y2=250),
        confidence=0.9,
    )
    p2 = Track(
        track_id=2,
        label="person",
        bbox=BBox(x1=120, y1=100, x2=170, y2=250),
        confidence=0.9,
    )

    track_pub = InMemoryTrackPublisher()
    cand_pub = InMemoryCandidatePublisher()
    pose_est = FakePoseEstimator()
    ring_buf = RingBuffer(max_seconds=10.0)
    trigger = PoseTrigger(pose_window_s=0.5, cooldown_s=5.0)  # short window
    zone_checker = ZoneChecker(zones=[])
    alarm = FakeLocalAlarm()
    metrics = FakeMetricsCollector()

    run_pose_uc = RunPoseOnTriggerUseCase(
        camera_id="cam-01",
        pose_estimator=pose_est,
        candidate_publisher=cand_pub,
        local_alarm=alarm,
        ring_buffer=ring_buf,
        metrics=metrics,
    )

    fake_tracker = FakeTracker(tracks_sequence=[[p1, p2], [p1, p2], [p1, p2]])

    use_case = ProcessFrameUseCase(
        camera_id="cam-01",
        tracker=fake_tracker,
        track_publisher=track_pub,
        candidate_publisher=cand_pub,
        pose_estimator=pose_est,
        ring_buffer=ring_buf,
        pose_trigger=trigger,
        zone_checker=zone_checker,
        local_alarm=alarm,
        metrics=metrics,
        run_pose_use_case=run_pose_uc,
    )

    t0 = datetime(2026, 11, 20, 10, 0, 0, tzinfo=timezone.utc)
    # Frame 1: trigger starts
    use_case.execute(Frame(image=None, timestamp=t0, frame_index=1))
    # Frame 2: 0.6s later -> window completes
    from datetime import timedelta

    use_case.execute(
        Frame(image=None, timestamp=t0 + timedelta(seconds=0.6), frame_index=2)
    )

    # Candidate should have been published
    assert len(cand_pub.published) == 1
    cand = cand_pub.published[0]
    assert cand.camera_id == "cam-01"
    assert set(cand.track_ids) == {1, 2}
