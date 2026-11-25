"""Unit tests for synthetic pose feature extraction."""

from collections import deque
from datetime import datetime, timedelta, timezone

from fog_edge.domain.detection import BBox, KeyPoint, Pose
from fog_edge.domain.pose_features import (
    compute_wrist_speed,
    evaluate_person_down,
)


def create_test_pose(
    track_id: int,
    lw_x: float = 100.0,
    lw_y: float = 150.0,
    rw_x: float = 120.0,
    rw_y: float = 150.0,
    is_upright: bool = True,
) -> Pose:
    """Creates a 17-keypoint synthetic pose with controllable wrist and spine points."""
    kps = []
    # Shoulder positions
    s_y = 100.0 if is_upright else 180.0
    s_x1, s_x2 = (90.0, 130.0) if is_upright else (60.0, 60.0)

    # Hip positions
    h_y = 160.0 if is_upright else 180.0
    h_x1, h_x2 = (90.0, 130.0) if is_upright else (120.0, 120.0)

    for i in range(17):
        if i == 5:
            kps.append(KeyPoint(x=s_x1, y=s_y, confidence=0.9))
        elif i == 6:
            kps.append(KeyPoint(x=s_x2, y=s_y, confidence=0.9))
        elif i == 9:
            kps.append(KeyPoint(x=lw_x, y=lw_y, confidence=0.9))
        elif i == 10:
            kps.append(KeyPoint(x=rw_x, y=rw_y, confidence=0.9))
        elif i == 11:
            kps.append(KeyPoint(x=h_x1, y=h_y, confidence=0.9))
        elif i == 12:
            kps.append(KeyPoint(x=h_x2, y=h_y, confidence=0.9))
        else:
            kps.append(KeyPoint(x=100.0, y=100.0, confidence=0.9))

    return Pose(keypoints=tuple(kps), track_id=track_id)


def test_wrist_speed_calculation():
    # Previous pose: wrists at (100, 150)
    p_prev = create_test_pose(track_id=1, lw_x=100.0, lw_y=150.0)
    # Current pose 0.2s later: wrists moved to (160, 150) -> displacement = 60 px
    p_curr = create_test_pose(track_id=1, lw_x=160.0, lw_y=150.0)

    torso_len = p_curr.torso_length
    assert torso_len > 0.0

    spd = compute_wrist_speed(p_prev, p_curr, dt_s=0.2)
    # spd should be (60 / torso_len) / 0.2
    expected = (60.0 / torso_len) / 0.2
    assert abs(spd - expected) < 0.01
    assert spd > 2.0  # considered fast arms


def test_wrist_speed_zero_when_stationary():
    p1 = create_test_pose(track_id=1, lw_x=100.0, lw_y=150.0)
    p2 = create_test_pose(track_id=1, lw_x=100.0, lw_y=150.0)
    assert compute_wrist_speed(p1, p2, dt_s=0.2) == 0.0


def test_evaluate_person_down():
    now = datetime(2026, 11, 20, 12, 0, 5, tzinfo=timezone.utc)
    # Upright bbox history (aspect_ratio = 40/120 = 0.33 < 0.8)
    upright_bbox = BBox(x1=100, y1=100, x2=140, y2=220)
    bbox_history = deque(
        [
            (now - timedelta(seconds=1.5), upright_bbox),
            (now - timedelta(seconds=1.0), upright_bbox),
        ]
    )

    # Now person is fallen on ground: aspect_ratio = 120/40 = 3.0 > 1.2
    fallen_bbox = BBox(x1=80, y1=180, x2=200, y2=220)
    fallen_pose = create_test_pose(track_id=1, is_upright=False)
    pose_history = deque(
        [(now - timedelta(seconds=1.0), create_test_pose(1, is_upright=True))]
    )

    is_down = evaluate_person_down(
        current_pose=fallen_pose,
        current_bbox=fallen_bbox,
        bbox_history=bbox_history,
        pose_history=pose_history,
        now=now,
    )
    assert is_down is True


def test_person_down_rejected_if_always_horizontal():
    now = datetime(2026, 11, 20, 12, 0, 5, tzinfo=timezone.utc)
    # Always horizontal (e.g. fallen luggage or bench detected as person)
    horizontal_box = BBox(x1=80, y1=180, x2=200, y2=220)
    bbox_history = deque(
        [
            (now - timedelta(seconds=1.5), horizontal_box),
            (now - timedelta(seconds=1.0), horizontal_box),
        ]
    )
    fallen_pose = create_test_pose(track_id=1, is_upright=False)

    is_down = evaluate_person_down(
        current_pose=fallen_pose,
        current_bbox=horizontal_box,
        bbox_history=bbox_history,
        pose_history=deque(),
        now=now,
    )
    # Rejected because was not vertical in the last 2s
    assert is_down is False
