"""Tests unitaires pour le TrackHistory et la détection de rôdeur."""

from datetime import datetime, timedelta, timezone

from fog_hub.domain.track_state import TrackHistory, TrackSnapshot


def _make_snapshot(
    track_id: int,
    label: str,
    camera_id: str,
    bbox: list[float],
    offset_s: float = 0.0,
) -> TrackSnapshot:
    t = datetime(2026, 11, 20, 12, 0, 0, tzinfo=timezone.utc) + timedelta(
        seconds=offset_s
    )
    return TrackSnapshot(
        track_id=track_id,
        label=label,
        bbox=bbox,
        confidence=0.9,
        camera_id=camera_id,
        captured_at=t,
    )


def test_track_history_duration_empty():
    history = TrackHistory(track_id=1, label="person", camera_id="cam-01")
    assert history.duration_seconds == 0.0


def test_track_history_duration_multiple_snapshots():
    history = TrackHistory(track_id=1, label="person", camera_id="cam-01")
    history.add(_make_snapshot(1, "person", "cam-01", [10, 10, 50, 150], offset_s=0))
    history.add(_make_snapshot(1, "person", "cam-01", [12, 10, 52, 150], offset_s=5))
    history.add(_make_snapshot(1, "person", "cam-01", [15, 10, 55, 150], offset_s=25))
    assert history.duration_seconds == 25.0


def test_track_history_latest():
    history = TrackHistory(track_id=2, label="car", camera_id="cam-02")
    s1 = _make_snapshot(2, "car", "cam-02", [100, 200, 400, 350], offset_s=0)
    s2 = _make_snapshot(2, "car", "cam-02", [105, 200, 405, 350], offset_s=1)
    history.add(s1)
    history.add(s2)
    assert history.latest == s2
