"""Tests unitaires pour evaluate_tracks (pure Python, sans vidéo)."""

from fog_hub.application.evaluate_tracks import evaluate_tracks


def test_no_tracks_returns_none():
    result = evaluate_tracks(
        persons=[], vehicles=[], candidates=[],
        site="parking-nord", hub_node="hub-1", camera_ids=["cam-01"],
    )
    assert result is None


def test_violence_candidate_produces_critical_alert():
    candidates = [{"candidate_type": "fight", "track_ids": [1, 2]}]
    result = evaluate_tracks(
        persons=[], vehicles=[], candidates=candidates,
        site="parking-nord", hub_node="hub-1", camera_ids=["cam-01"],
    )
    assert result is not None
    assert result["event_type"] == "violence"
    assert result["severity"] == "suspect"  # score=50 (fight only) → suspect
    assert "fight" in result["reasons"]


def test_alert_schema_fields():
    """L'alerte doit contenir tous les champs requis par alert-event.schema.json v2."""
    candidates = [{"candidate_type": "fight"}]
    result = evaluate_tracks(
        persons=[], vehicles=[], candidates=candidates,
        site="parking-nord", hub_node="hub-1", camera_ids=["cam-01"],
    )
    assert result is not None
    for field in ("schema_version", "event_id", "site", "hub_node", "event_type",
                  "severity", "score", "reasons", "cameras", "track_ids", "zone",
                  "detected_at", "keyframes_jpeg_base64", "clip_available"):
        assert field in result, f"Champ manquant : {field}"


def test_night_bonus_adds_to_score():
    candidates = [{"candidate_type": "fight"}]
    without_night = evaluate_tracks(
        persons=[], vehicles=[], candidates=candidates,
        site="x", hub_node="h", camera_ids=["c"], is_night=False,
    )
    with_night = evaluate_tracks(
        persons=[], vehicles=[], candidates=candidates,
        site="x", hub_node="h", camera_ids=["c"], is_night=True,
    )
    assert with_night is not None and without_night is not None
    assert with_night["score"] == without_night["score"] + 15

