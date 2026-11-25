"""Contract tests validating track events against contracts/track-event.schema.json."""

import json
from pathlib import Path

import jsonschema
import pytest

SCHEMA_PATH = (
    Path(__file__).resolve().parents[3] / "contracts" / "track-event.schema.json"
)


@pytest.fixture
def track_schema() -> dict:
    assert SCHEMA_PATH.is_file(), f"Schema file not found at {SCHEMA_PATH}"
    with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def test_valid_track_message(track_schema):
    valid_message = {
        "schema_version": 1,
        "camera_id": "cam-01",
        "frame_ts": "2026-11-20T22:14:03.200Z",
        "tracks": [
            {
                "track_id": 12,
                "label": "person",
                "bbox": [120.0, 80.0, 340.0, 460.0],
                "confidence": 0.87,
            },
            {
                "track_id": 3,
                "label": "car",
                "bbox": [400.0, 200.0, 900.0, 480.0],
                "confidence": 0.93,
            },
        ],
        "lost_ids_hint": [8],
    }
    # Should validate without raising
    jsonschema.validate(instance=valid_message, schema=track_schema)


def test_invalid_track_message_missing_camera_id(track_schema):
    invalid_message = {
        "schema_version": 1,
        "frame_ts": "2026-11-20T22:14:03.200Z",
        "tracks": [],
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=invalid_message, schema=track_schema)


def test_invalid_track_label(track_schema):
    invalid_message = {
        "schema_version": 1,
        "camera_id": "cam-01",
        "frame_ts": "2026-11-20T22:14:03.200Z",
        "tracks": [
            {
                "track_id": 1,
                "label": "airplane",  # invalid label
                "bbox": [0, 0, 10, 10],
                "confidence": 0.9,
            }
        ],
    }
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=invalid_message, schema=track_schema)
