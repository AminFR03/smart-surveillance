"""Unit tests for detection and pose domain objects."""

import pytest
from datetime import datetime, timezone
from fog_edge.domain.detection import BBox, Frame, KeyPoint, Pose, Track


def test_bbox_properties():
    box = BBox(x1=100.0, y1=200.0, x2=300.0, y2=600.0)
    assert box.width == 200.0
    assert box.height == 400.0
    assert box.area == 80000.0
    assert box.center == (200.0, 400.0)
    assert box.bottom_center == (200.0, 600.0)
    assert box.aspect_ratio == 0.5  # 200 / 400


def test_bbox_invalid_raises():
    with pytest.raises(ValueError):
        BBox(x1=300.0, y1=200.0, x2=100.0, y2=400.0)


def test_bbox_iou():
    box1 = BBox(x1=0.0, y1=0.0, x2=10.0, y2=10.0)
    box2 = BBox(x1=5.0, y1=0.0, x2=15.0, y2=10.0)
    # intersection: [5, 0] to [10, 10] = 5 * 10 = 50
    # union: 100 + 100 - 50 = 150
    # iou = 50 / 150 = 1/3
    assert pytest.approx(box1.iou(box2), 0.001) == 1.0 / 3.0

    # Non-overlapping
    box3 = BBox(x1=20.0, y1=20.0, x2=30.0, y2=30.0)
    assert box1.iou(box3) == 0.0


def test_track_serialization():
    box = BBox(x1=10.2, y1=20.4, x2=50.6, y2=100.8)
    track = Track(track_id=42, label="person", bbox=box, confidence=0.895)
    d = track.to_dict()

    assert d["track_id"] == 42
    assert d["label"] == "person"
    assert d["bbox"] == [10.2, 20.4, 50.6, 100.8]
    assert d["confidence"] == 0.895


def test_pose_properties_and_accessors():
    # 17 keypoints
    kps = []
    for i in range(17):
        kps.append(KeyPoint(x=100.0 + i, y=200.0 + i * 2, confidence=0.9))
    pose = Pose(keypoints=tuple(kps), track_id=1)

    assert pose.nose.x == 100.0
    assert pose.left_shoulder.x == 105.0
    assert pose.right_shoulder.x == 106.0
    assert pose.left_wrist.x == 109.0
    assert pose.right_wrist.x == 110.0
    assert pose.left_hip.x == 111.0
    assert pose.right_hip.x == 112.0

    # Torso length
    assert pose.torso_length > 0.0


def test_pose_must_have_17_keypoints():
    with pytest.raises(ValueError):
        Pose(keypoints=(KeyPoint(x=0, y=0, confidence=1.0),), track_id=1)

