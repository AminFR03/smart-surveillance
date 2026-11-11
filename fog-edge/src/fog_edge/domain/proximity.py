"""Proximity and velocity calculations between tracked entities (pure Python)."""

import math
from typing import Optional
from fog_edge.domain.detection import BBox, Track


def distance_ratio(track_a: Track, track_b: Track) -> float:
    """Computes normalized distance ratio between two tracked entities.

    Defined as: distance between centers divided by the average width of both bounding boxes.
    This normalization makes the metric approximately scale- and camera-distance invariant:
    - distance_ratio < 1.0 : tracks are closer than their average width (close contact).
    - distance_ratio < 0.5 : overlapping or very close physical interaction.
    """
    ca_x, ca_y = track_a.bbox.center
    cb_x, cb_y = track_b.bbox.center
    center_dist = math.sqrt((ca_x - cb_x) ** 2 + (ca_y - cb_y) ** 2)

    avg_width = (track_a.bbox.width + track_b.bbox.width) / 2.0
    if avg_width < 1e-5:
        return 999.0

    return center_dist / avg_width


def center_speed(bbox_prev: BBox, bbox_curr: BBox, dt_seconds: float) -> float:
    """Calculates center displacement velocity in pixels/second."""
    if dt_seconds <= 1e-5:
        return 0.0

    p_prev = bbox_prev.center
    p_curr = bbox_curr.center
    dist = math.sqrt((p_curr[0] - p_prev[0]) ** 2 + (p_curr[1] - p_prev[1]) ** 2)
    return dist / dt_seconds


def is_vehicle_moving(speed_px_per_s: float, threshold_px_per_s: float = 20.0) -> bool:
    """Determines whether a vehicle is actively moving based on speed threshold."""
    return speed_px_per_s >= threshold_px_per_s


def are_tracks_co_moving(
    bbox_a_prev: BBox,
    bbox_a_curr: BBox,
    bbox_b_prev: BBox,
    bbox_b_curr: BBox,
    dt_seconds: float,
    speed_tolerance: float = 0.4,
    angle_tolerance_rad: float = 0.5,
) -> bool:
    """Checks if two tracks move in roughly the same direction at similar speed.

    Used as an anti-false-positive heuristic: people walking together side by side
    often have distance_ratio < 1.0 but are simply walking companionably, not fighting.
    """
    if dt_seconds <= 1e-5:
        return False

    dx_a = bbox_a_curr.center[0] - bbox_a_prev.center[0]
    dy_a = bbox_a_curr.center[1] - bbox_a_prev.center[1]
    dx_b = bbox_b_curr.center[0] - bbox_b_prev.center[0]
    dy_b = bbox_b_curr.center[1] - bbox_b_prev.center[1]

    speed_a = math.sqrt(dx_a**2 + dy_a**2) / dt_seconds
    speed_b = math.sqrt(dx_b**2 + dy_b**2) / dt_seconds

    # Both must be moving at significant speed
    if speed_a < 10.0 or speed_b < 10.0:
        return False

    # Speed ratio close to 1
    speed_diff = abs(speed_a - speed_b) / max(speed_a, speed_b)
    if speed_diff > speed_tolerance:
        return False

    # Angles between motion vectors
    angle_a = math.atan2(dy_a, dx_a)
    angle_b = math.atan2(dy_b, dx_b)
    angle_diff = abs(angle_a - angle_b)
    if angle_diff > math.pi:
        angle_diff = 2 * math.pi - angle_diff

    return angle_diff <= angle_tolerance_rad

