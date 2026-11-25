"""Pose estimation trigger logic with hysteresis and cooldown (pure Python)."""

from dataclasses import dataclass
from datetime import datetime
from typing import Sequence

from fog_edge.domain.detection import Track
from fog_edge.domain.proximity import center_speed, distance_ratio, is_vehicle_moving


@dataclass
class TriggerSession:
    """Ongoing active pose observation window for a pair of tracks."""

    pair_key: tuple[int, int]
    start_time: datetime
    track_ids: list[int]
    trigger_reason: str
    active: bool = True


class PoseTrigger:
    """Manages conditional execution of pose estimation to conserve CPU.

    The pose model only executes when:
    1. Two persons are in close proximity (distance_ratio < distance_threshold), OR
    2. A person is close to a moving vehicle.

    Hysteresis:
    - Once triggered, the window remains active for pose_window_s seconds.
    - After completion, a cooldown_s period prevents duplicate triggers on the same pair.
    """

    def __init__(
        self,
        pose_window_s: float = 3.0,
        cooldown_s: float = 5.0,
        distance_threshold: float = 1.5,
        vehicle_speed_threshold: float = 20.0,
    ) -> None:
        self.pose_window_s = pose_window_s
        self.cooldown_s = cooldown_s
        self.distance_threshold = distance_threshold
        self.vehicle_speed_threshold = vehicle_speed_threshold

        self.active_sessions: dict[tuple[int, int], TriggerSession] = {}
        self.cooldown_until: dict[tuple[int, int], datetime] = {}
        self.prev_tracks: dict[int, tuple[datetime, Track]] = {}

    def should_run_pose(
        self, tracks: Sequence[Track], now: datetime
    ) -> tuple[bool, list[int], list[TriggerSession]]:
        """Evaluates whether pose estimation should be invoked on this frame.

        Returns:
            (should_run, relevant_person_track_ids, completed_sessions)
        """
        # 1. Update active sessions and detect completed windows
        completed_sessions: list[TriggerSession] = []
        expired_keys = []

        for pair_key, session in self.active_sessions.items():
            elapsed = (now - session.start_time).total_seconds()
            if elapsed >= self.pose_window_s:
                session.active = False
                completed_sessions.append(session)
                expired_keys.append(pair_key)
                # Set cooldown
                self.cooldown_until[pair_key] = now

        for k in expired_keys:
            del self.active_sessions[k]

        # 2. Check for new trigger conditions among current tracks
        persons = [t for t in tracks if t.label == "person"]
        vehicles = [
            t for t in tracks if t.label in ("car", "truck", "motorcycle", "bus")
        ]

        # 2a. Person-Person proximity
        for i in range(len(persons)):
            for j in range(i + 1, len(persons)):
                p1, p2 = persons[i], persons[j]
                pair_key = (
                    min(p1.track_id, p2.track_id),
                    max(p1.track_id, p2.track_id),
                )

                dist = distance_ratio(p1, p2)
                if dist < self.distance_threshold:
                    if self._can_trigger(pair_key, now):
                        self.active_sessions[pair_key] = TriggerSession(
                            pair_key=pair_key,
                            start_time=now,
                            track_ids=[p1.track_id, p2.track_id],
                            trigger_reason="close_contact",
                        )

        # 2b. Person near moving vehicle
        for p in persons:
            for v in vehicles:
                pair_key = (min(p.track_id, v.track_id), max(p.track_id, v.track_id))
                dist = distance_ratio(p, v)

                if dist < self.distance_threshold:
                    # Check if vehicle is moving
                    v_moving = False
                    if v.track_id in self.prev_tracks:
                        prev_ts, prev_v = self.prev_tracks[v.track_id]
                        dt = (now - prev_ts).total_seconds()
                        if dt > 0:
                            spd = center_speed(prev_v.bbox, v.bbox, dt)
                            if is_vehicle_moving(spd, self.vehicle_speed_threshold):
                                v_moving = True

                    if v_moving and self._can_trigger(pair_key, now):
                        self.active_sessions[pair_key] = TriggerSession(
                            pair_key=pair_key,
                            start_time=now,
                            track_ids=[p.track_id],  # only run pose on the person!
                            trigger_reason="vehicle_impact",
                        )

        # Update previous tracks cache
        self.prev_tracks = {t.track_id: (now, t) for t in tracks}

        # 3. Determine all person track IDs that need pose this frame
        relevant_track_ids_set: set[int] = set()
        for session in self.active_sessions.values():
            for tid in session.track_ids:
                # Ensure it's a person
                for p in persons:
                    if p.track_id == tid:
                        relevant_track_ids_set.add(tid)

        should_run = len(relevant_track_ids_set) > 0
        return should_run, list(relevant_track_ids_set), completed_sessions

    def _can_trigger(self, pair_key: tuple[int, int], now: datetime) -> bool:
        if pair_key in self.active_sessions:
            return False  # Already in an active window
        if pair_key in self.cooldown_until:
            elapsed = (now - self.cooldown_until[pair_key]).total_seconds()
            if elapsed < self.cooldown_s:
                return False  # Still in cooling off period
        return True
