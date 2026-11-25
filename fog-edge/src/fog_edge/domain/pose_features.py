"""Extraction of behavioral features from human pose and tracking history (pure Python)."""

import math
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from fog_edge.domain.detection import BBox, Pose, Track


@dataclass
class PoseFeatures:
    """Aggregated raw features extracted over a trigger observation window."""

    min_distance_ratio: float = 999.0
    wrist_speed_max: float = 0.0  # in torso-lengths / second
    duration_s: float = 0.0
    aspect_ratio_change: float = 0.0
    is_person_down: bool = False
    close_contact_duration_s: float = 0.0

    def to_dict(self) -> dict[str, float | bool]:
        return {
            "min_distance_ratio": round(self.min_distance_ratio, 3),
            "wrist_speed_max": round(self.wrist_speed_max, 3),
            "duration_s": round(self.duration_s, 2),
            "aspect_ratio_change": round(self.aspect_ratio_change, 3),
            "is_person_down": self.is_person_down,
            "close_contact_duration_s": round(self.close_contact_duration_s, 2),
        }


def compute_wrist_speed(pose_prev: Pose, pose_curr: Pose, dt_s: float) -> float:
    """Computes normalized wrist speed in (torso lengths) / second.

    Tracks points 9 (left_wrist) and 10 (right_wrist).
    Dividing displacement by torso length makes it camera-distance invariant.
    """
    if dt_s <= 1e-4:
        return 0.0

    torso_len = max(pose_curr.torso_length, pose_prev.torso_length)
    if torso_len < 5.0:  # Torso too small / occluded to reliably normalize
        return 0.0

    # Left wrist displacement
    lw_prev = pose_prev.left_wrist
    lw_curr = pose_curr.left_wrist
    dist_lw = math.sqrt((lw_curr.x - lw_prev.x) ** 2 + (lw_curr.y - lw_prev.y) ** 2)

    # Right wrist displacement
    rw_prev = pose_prev.right_wrist
    rw_curr = pose_curr.right_wrist
    dist_rw = math.sqrt((rw_curr.x - rw_prev.x) ** 2 + (rw_curr.y - rw_prev.y) ** 2)

    max_dist = max(dist_lw, dist_rw)
    normalized_speed = (max_dist / torso_len) / dt_s
    return normalized_speed


def evaluate_person_down(
    current_pose: Optional[Pose],
    current_bbox: BBox,
    bbox_history: deque[tuple[datetime, BBox]],
    pose_history: deque[tuple[datetime, Pose]],
    now: datetime,
    window_s: float = 2.0,
) -> bool:
    """Evaluates whether a tracked person has fallen down.

    Criteria (per Section 6.2 & 7):
    1. Current bbox aspect ratio (width / height) > 1.2 (horizontal bounding box).
    2. Shoulder-to-hip vector is near horizontal (< 35 degrees from horizontal).
    3. Person was previously upright (aspect ratio < 0.8 or torso nearly vertical)
       within the preceding window_s seconds.
    """
    # 1. Bbox check
    if current_bbox.aspect_ratio < 1.2:
        return False

    # 2. Pose spine orientation check (if keypoints available)
    if current_pose is not None:
        sx, sy = current_pose.mid_shoulders
        hx, hy = current_pose.mid_hips
        dx = abs(sx - hx)
        dy = abs(sy - hy)
        # Spine angle from horizontal: dy/dx should be small (< 0.7 => < ~35 deg)
        if dx > 1e-4:
            spine_slope = dy / dx
            if spine_slope > 0.8:  # Still mostly vertical
                return False

    # 3. Was vertical in the last window_s seconds?
    was_vertical = False
    for ts, prev_box in bbox_history:
        if (now - ts).total_seconds() <= window_s:
            if prev_box.aspect_ratio <= 0.8:  # clearly vertical
                was_vertical = True
                break

    return was_vertical


@dataclass
class TrackObservation:
    timestamp: datetime
    bbox: BBox
    pose: Optional[Pose] = None


class PoseFeatureTracker:
    """Tracks pose and geometry history per track_id over a sliding observation window."""

    def __init__(self, window_s: float = 3.0) -> None:
        self.window_s = window_s
        self.history: dict[int, deque[TrackObservation]] = {}

    def update(
        self,
        track_id: int,
        bbox: BBox,
        timestamp: datetime,
        pose: Optional[Pose] = None,
    ) -> None:
        if track_id not in self.history:
            self.history[track_id] = deque()

        q = self.history[track_id]
        q.append(TrackObservation(timestamp=timestamp, bbox=bbox, pose=pose))

        # Evict old entries beyond window_s
        while q and (timestamp - q[0].timestamp).total_seconds() > self.window_s * 2.0:
            q.popleft()

    def compute_features_for_pair(
        self, track_a: Track, track_b: Track, now: datetime, dist_ratio: float
    ) -> PoseFeatures:
        """Computes combined behavioral features for two interacting tracks."""
        q_a = self.history.get(track_a.track_id, deque())
        q_b = self.history.get(track_b.track_id, deque())

        max_wrist_speed = 0.0
        # Calculate wrist speed across history for track a
        poses_a = [obs for obs in q_a if obs.pose is not None]
        for i in range(1, len(poses_a)):
            dt = (poses_a[i].timestamp - poses_a[i - 1].timestamp).total_seconds()
            prev_pose, cur_pose = poses_a[i - 1].pose, poses_a[i].pose
            if dt > 0 and prev_pose is not None and cur_pose is not None:
                spd = compute_wrist_speed(prev_pose, cur_pose, dt)
                if spd > max_wrist_speed:
                    max_wrist_speed = spd

        # Calculate wrist speed across history for track b
        poses_b = [obs for obs in q_b if obs.pose is not None]
        for i in range(1, len(poses_b)):
            dt = (poses_b[i].timestamp - poses_b[i - 1].timestamp).total_seconds()
            prev_pose, cur_pose = poses_b[i - 1].pose, poses_b[i].pose
            if dt > 0 and prev_pose is not None and cur_pose is not None:
                spd = compute_wrist_speed(prev_pose, cur_pose, dt)
                if spd > max_wrist_speed:
                    max_wrist_speed = spd

        # Person down check for either track
        person_down_a = False
        if q_a:
            b_hist = deque((obs.timestamp, obs.bbox) for obs in q_a)
            p_hist = deque(
                (obs.timestamp, obs.pose) for obs in q_a if obs.pose is not None
            )
            latest_pose = q_a[-1].pose
            person_down_a = evaluate_person_down(
                latest_pose, track_a.bbox, b_hist, p_hist, now
            )

        person_down_b = False
        if q_b:
            b_hist = deque((obs.timestamp, obs.bbox) for obs in q_b)
            p_hist = deque(
                (obs.timestamp, obs.pose) for obs in q_b if obs.pose is not None
            )
            latest_pose = q_b[-1].pose
            person_down_b = evaluate_person_down(
                latest_pose, track_b.bbox, b_hist, p_hist, now
            )

        # Aspect ratio change
        initial_ar = q_a[0].bbox.aspect_ratio if q_a else track_a.bbox.aspect_ratio
        current_ar = track_a.bbox.aspect_ratio
        ar_change = abs(current_ar - initial_ar)

        duration = (now - q_a[0].timestamp).total_seconds() if q_a else 0.0

        return PoseFeatures(
            min_distance_ratio=dist_ratio,
            wrist_speed_max=max_wrist_speed,
            duration_s=duration,
            aspect_ratio_change=ar_change,
            is_person_down=(person_down_a or person_down_b),
            close_contact_duration_s=duration if dist_ratio < 1.0 else 0.0,
        )

    def prune_lost_tracks(self, active_track_ids: set[int]) -> None:
        """Removes track histories that are no longer active."""
        to_del = [tid for tid in self.history if tid not in active_track_ids]
        for tid in to_del:
            del self.history[tid]
