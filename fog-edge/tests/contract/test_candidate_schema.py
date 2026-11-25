"""Contract tests validating candidate events against contracts/candidate-event.schema.json."""

import json
from pathlib import Path

import jsonschema
import pytest

SCHEMA_PATH = (
    Path(__file__).resolve().parents[3] / "contracts" / "candidate-event.schema.json"
)


@pytest.fixture
def candidate_schema() -> dict:
    assert SCHEMA_PATH.is_file(), f"Schema file not found at {SCHEMA_PATH}"
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_valid_candidate_message(candidate_schema):
    valid_message = {
        "schema_version": 1,
        "candidate_id": "7b0f6f0e-5f5b-4f0e-9a3e-1c2d3e4f5a6b",
        "camera_id": "cam-01",
        "type": "close_contact",
        "track_ids": [12, 15],
        "frame_ts": "2026-11-20T22:14:03.200Z",
        "window_s": 3.0,
        "features": {
            "min_distance_ratio": 0.35,
            "wrist_speed_max": 2.4,
            "duration_s": 1.8,
            "aspect_ratio_change": 1.7,
        },
        "keyframes_jpeg_base64": [
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        ],
    }
    jsonschema.validate(instance=valid_message, schema=candidate_schema)


def test_invalid_candidate_unknown_type(candidate_schema):
    invalid_message = {
        "schema_version": 1,
        "candidate_id": "7b0f6f0e-5f5b-4f0e-9a3e-1c2d3e4f5a6b",
        "camera_id": "cam-01",
        "type": "unknown_incident",
        "track_ids": [1],
        "frame_ts": "2026-11-20T22:14:03.200Z",
        "window_s": 3.0,
        "features": {},
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=invalid_message, schema=candidate_schema)


def test_invalid_candidate_empty_track_ids(candidate_schema):
    invalid_message = {
        "schema_version": 1,
        "candidate_id": "7b0f6f0e-5f5b-4f0e-9a3e-1c2d3e4f5a6b",
        "camera_id": "cam-01",
        "type": "person_down",
        "track_ids": [],  # MinItems: 1
        "frame_ts": "2026-11-20T22:14:03.200Z",
        "window_s": 3.0,
        "features": {},
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=invalid_message, schema=candidate_schema)
