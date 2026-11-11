"""Contract validation tests for fog-hub alert outputs."""

import uuid
from fog_hub.application.evaluate_tracks import evaluate_tracks


def test_alert_conforms_to_v2_spec():
    candidates = [{"candidate_type": "fight", "track_ids": [1, 2]}]
    alert = evaluate_tracks(
        persons=[],
        vehicles=[],
        candidates=candidates,
        site="parking-nord",
        hub_node="hub-1",
        camera_ids=["cam-01"],
        zone="zone-a",
        is_night=True,
    )
    assert alert is not None
    assert alert["schema_version"] == 2
    assert uuid.UUID(alert["event_id"])
    assert alert["site"] == "parking-nord"
    assert alert["hub_node"] == "hub-1"
    assert alert["event_type"] in ("loitering", "intrusion", "violence", "vehicle_theft")
    assert alert["severity"] in ("info", "suspect", "critical")
    assert 0 <= alert["score"] <= 100
    assert isinstance(alert["reasons"], list)
    assert isinstance(alert["cameras"], list)
    assert isinstance(alert["track_ids"], list)
    assert isinstance(alert["keyframes_jpeg_base64"], list)
    assert isinstance(alert["clip_available"], bool)

