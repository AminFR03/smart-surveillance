"""Unit tests for proximity and velocity metrics."""

import pytest

from fog_edge.domain.detection import BBox, Track
from fog_edge.domain.proximity import (
    are_tracks_co_moving,
    center_speed,
    distance_ratio,
    is_vehicle_moving,
)


def test_distance_ratio_unit():
    # Width = 100 for both
    # Box A center: (50, 50)
    # Box B center: (150, 50) => center distance = 100
    # Average width = 100 => distance_ratio = 1.0
    t1 = Track(
        track_id=1,
        label="person",
        bbox=BBox(x1=0, y1=0, x2=100, y2=100),
        confidence=0.9,
    )
    t2 = Track(
        track_id=2,
        label="person",
        bbox=BBox(x1=100, y1=0, x2=200, y2=100),
        confidence=0.9,
    )

    ratio = distance_ratio(t1, t2)
    assert pytest.approx(ratio, 0.01) == 1.0


def test_distance_ratio_overlapping():
    t1 = Track(
        track_id=1,
        label="person",
        bbox=BBox(x1=0, y1=0, x2=100, y2=100),
        confidence=0.9,
    )
    t2 = Track(
        track_id=2,
        label="person",
        bbox=BBox(x1=20, y1=0, x2=120, y2=100),
        confidence=0.9,
    )
    # Center distance: 20, average width: 100 => ratio: 0.2
    ratio = distance_ratio(t1, t2)
    assert ratio < 0.5


def test_distance_ratio_far_apart():
    t1 = Track(
        track_id=1,
        label="person",
        bbox=BBox(x1=0, y1=0, x2=100, y2=100),
        confidence=0.9,
    )
    t2 = Track(
        track_id=2,
        label="person",
        bbox=BBox(x1=500, y1=0, x2=600, y2=100),
        confidence=0.9,
    )
    ratio = distance_ratio(t1, t2)
    assert ratio > 2.0


def test_center_speed():
    b_prev = BBox(x1=0, y1=0, x2=50, y2=50)  # center (25, 25)
    b_curr = BBox(x1=30, y1=40, x2=80, y2=90)  # center (55, 65)
    # dx = 30, dy = 40 => distance = 50
    # dt = 0.5 s => speed = 100 px/s
    spd = center_speed(b_prev, b_curr, dt_seconds=0.5)
    assert pytest.approx(spd, 0.01) == 100.0


def test_is_vehicle_moving():
    assert is_vehicle_moving(35.0, threshold_px_per_s=20.0) is True
    assert is_vehicle_moving(10.0, threshold_px_per_s=20.0) is False


def test_are_tracks_co_moving():
    # Two people walking side-by-side to the right
    # Person A moves from (100, 100) to (140, 100)
    a_prev = BBox(x1=80, y1=50, x2=120, y2=150)
    a_curr = BBox(x1=120, y1=50, x2=160, y2=150)

    # Person B moves from (130, 100) to (170, 100)
    b_prev = BBox(x1=110, y1=50, x2=150, y2=150)
    b_curr = BBox(x1=150, y1=50, x2=190, y2=150)

    assert are_tracks_co_moving(a_prev, a_curr, b_prev, b_curr, dt_seconds=1.0) is True

    # Person B walking in opposite direction (to the left)
    b_curr_opposite = BBox(x1=70, y1=50, x2=110, y2=150)
    assert (
        are_tracks_co_moving(a_prev, a_curr, b_prev, b_curr_opposite, dt_seconds=1.0)
        is False
    )
