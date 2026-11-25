"""Unit tests for pose trigger state, hysteresis, and cooldown logic."""

from datetime import datetime, timedelta, timezone

from fog_edge.domain.detection import BBox, Track
from fog_edge.domain.trigger import PoseTrigger


def test_trigger_two_persons_close():
    trigger = PoseTrigger(pose_window_s=3.0, cooldown_s=5.0, distance_threshold=1.0)
    t0 = datetime(2026, 11, 20, 10, 0, 0, tzinfo=timezone.utc)

    # 1. Two persons far apart: distance_ratio > 1.0
    p1 = Track(
        track_id=1, label="person", bbox=BBox(x1=0, y1=0, x2=50, y2=150), confidence=0.9
    )
    p2 = Track(
        track_id=2,
        label="person",
        bbox=BBox(x1=300, y1=0, x2=350, y2=150),
        confidence=0.9,
    )

    should_run, ids, completed = trigger.should_run_pose([p1, p2], t0)
    assert should_run is False
    assert len(ids) == 0

    # 2. Persons move close: distance_ratio < 1.0
    p2_close = Track(
        track_id=2,
        label="person",
        bbox=BBox(x1=30, y1=0, x2=80, y2=150),
        confidence=0.9,
    )
    t1 = t0 + timedelta(seconds=0.2)
    should_run, ids, completed = trigger.should_run_pose([p1, p2_close], t1)

    assert should_run is True
    assert set(ids) == {1, 2}
    assert len(completed) == 0

    # 3. During the 3s window, trigger remains active
    t2 = t1 + timedelta(seconds=1.5)
    should_run, ids, completed = trigger.should_run_pose([p1, p2_close], t2)
    assert should_run is True
    assert len(completed) == 0

    # 4. Window expiration after 3.0s
    t3 = t1 + timedelta(seconds=3.2)
    should_run, ids, completed = trigger.should_run_pose([p1, p2_close], t3)
    # Session completes
    assert len(completed) == 1
    assert completed[0].pair_key == (1, 2)

    # 5. Cooldown: cannot retrigger immediately at t1 + 4s (< 5s cooldown)
    t4 = t1 + timedelta(seconds=4.0)
    should_run, ids, completed = trigger.should_run_pose([p1, p2_close], t4)
    assert should_run is False

    # 6. After cooldown (t1 + 3.2s + 5.5s = 8.7s) -> can trigger again
    t5 = t3 + timedelta(seconds=5.5)
    should_run, ids, completed = trigger.should_run_pose([p1, p2_close], t5)
    assert should_run is True


def test_trigger_person_near_moving_vehicle():
    trigger = PoseTrigger(pose_window_s=3.0, vehicle_speed_threshold=20.0)
    t0 = datetime(2026, 11, 20, 10, 0, 0, tzinfo=timezone.utc)

    # Person and vehicle
    person = Track(
        track_id=1,
        label="person",
        bbox=BBox(x1=50, y1=100, x2=90, y2=200),
        confidence=0.9,
    )
    # First frame: vehicle at (100, 100)
    car_f1 = Track(
        track_id=10,
        label="car",
        bbox=BBox(x1=100, y1=100, x2=300, y2=250),
        confidence=0.9,
    )

    trigger.should_run_pose([person, car_f1], t0)

    # Second frame 0.2s later: car moved to (120, 100) => dx=20px in 0.2s = 100 px/s > 20 px/s
    t1 = t0 + timedelta(seconds=0.2)
    car_f2 = Track(
        track_id=10,
        label="car",
        bbox=BBox(x1=120, y1=100, x2=320, y2=250),
        confidence=0.9,
    )

    should_run, ids, completed = trigger.should_run_pose([person, car_f2], t1)
    assert should_run is True
    # Pose is only run on person (id=1), not car (id=10)
    assert ids == [1]
