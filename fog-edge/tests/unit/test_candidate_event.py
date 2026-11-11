"""Unit tests for CandidateEvent domain entity and validation."""

from datetime import datetime, timezone
from fog_edge.domain.candidate_event import CandidateEvent


def test_candidate_event_to_dict():
    ts = datetime(2026, 11, 20, 14, 30, 0, tzinfo=timezone.utc)
    event = CandidateEvent(
        camera_id="cam-01",
        type="close_contact",
        track_ids=[12, 15],
        frame_ts=ts,
        window_s=3.0,
        features={"min_distance_ratio": 0.45, "wrist_speed_max": 2.1},
        keyframes_jpeg_base64=["dGVzdF9pbWFnZQ=="],
    )
    d = event.to_dict()

    assert d["schema_version"] == 1
    assert d["camera_id"] == "cam-01"
    assert d["type"] == "close_contact"
    assert d["track_ids"] == [12, 15]
    assert d["frame_ts"].endswith("Z")
    assert d["window_s"] == 3.0
    assert d["features"]["min_distance_ratio"] == 0.45
    assert len(d["keyframes_jpeg_base64"]) == 1


def test_candidate_event_validation_passes():
    event = CandidateEvent(
        camera_id="cam-01",
        type="fast_arms",
        track_ids=[3, 4],
        features={"wrist_speed_max": 3.2},
    )
    errors = event.validate()
    assert errors == []


def test_candidate_event_validation_catches_errors():
    # Empty camera_id and track_ids
    event = CandidateEvent(
        camera_id="",
        type="person_down",
        track_ids=[],
        features={},
    )
    errors = event.validate()
    assert any("camera_id" in e for e in errors)
    assert any("track_ids" in e for e in errors)


def test_candidate_event_rejects_oversized_keyframes():
    # Keyframe > 150KB (approx 200,000 base64 chars = ~150KB)
    large_b64 = "A" * 250000
    event = CandidateEvent(
        camera_id="cam-01",
        type="close_contact",
        track_ids=[1],
        features={},
        keyframes_jpeg_base64=[large_b64],
    )
    errors = event.validate()
    assert any("150 KB limit" in e for e in errors)

