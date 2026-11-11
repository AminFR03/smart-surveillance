from datetime import datetime, timedelta, timezone

import pytest

from alerts_api.domain.alert import (
    EVENT_TYPES,
    MAX_PHOTO_BYTES,
    keyframe_key_for,
    severity_for,
    validate_photo,
)
from alerts_api.domain.errors import InvalidAlert
from tests.builders import JPEG, an_alert


class TestAlert:
    def test_a_valid_alert_is_created(self) -> None:
        alert = an_alert()

        assert alert.event_type == "loitering"
        assert alert.cameras == ("cam-01", "cam-02")

    @pytest.mark.parametrize("event_type", sorted(EVENT_TYPES))
    def test_accepts_every_event_type(self, event_type: str) -> None:
        assert an_alert(event_type=event_type).event_type == event_type

    @pytest.mark.parametrize("event_type", ["theft", "Loitering", ""])
    def test_rejects_unknown_event_type(self, event_type: str) -> None:
        with pytest.raises(InvalidAlert, match="event_type"):
            an_alert(event_type=event_type)

    @pytest.mark.parametrize("score", [-1, 101])
    def test_rejects_score_out_of_range(self, score: int) -> None:
        with pytest.raises(InvalidAlert, match="score"):
            an_alert(score=score)

    @pytest.mark.parametrize(
        ("score", "severity"),
        [(0, "info"), (29, "info"), (30, "suspect"), (59, "suspect"), (60, "critical")],
    )
    def test_severity_follows_the_score_thresholds(self, score: int, severity: str) -> None:
        assert severity_for(score) == severity
        assert an_alert(score=score, severity=severity).severity == severity

    def test_rejects_a_severity_that_does_not_match_the_score(self) -> None:
        with pytest.raises(InvalidAlert, match="severity"):
            an_alert(score=75, severity="suspect")

    def test_rejects_unknown_reasons(self) -> None:
        with pytest.raises(InvalidAlert, match="unknown reasons"):
            an_alert(reasons=("loitering_near_car", "suspicious_hat"))

    @pytest.mark.parametrize("reasons", [("night",), ("multi_camera",), ("night", "multi_camera")])
    def test_rejects_bonus_reasons_alone(self, reasons: tuple[str, ...]) -> None:
        with pytest.raises(InvalidAlert, match="bonuses"):
            an_alert(reasons=reasons)

    @pytest.mark.parametrize("field", ["reasons", "cameras"])
    def test_rejects_empty_lists(self, field: str) -> None:
        with pytest.raises(InvalidAlert, match=field):
            an_alert(**{field: ()})

    @pytest.mark.parametrize(
        ("field", "value"),
        [("reasons", ("fight", "fight")), ("cameras", ("cam-01", "cam-01"))],
    )
    def test_rejects_duplicates(self, field: str, value: tuple[str, ...]) -> None:
        with pytest.raises(InvalidAlert, match=field):
            an_alert(**{field: value})

    @pytest.mark.parametrize("track_ids", [(1, 1), (-1,)])
    def test_rejects_invalid_track_ids(self, track_ids: tuple[int, ...]) -> None:
        with pytest.raises(InvalidAlert, match="track_ids"):
            an_alert(track_ids=track_ids)

    def test_accepts_no_track_and_no_zone(self) -> None:
        alert = an_alert(track_ids=(), zone=None)

        assert alert.track_ids == ()
        assert alert.zone is None

    @pytest.mark.parametrize("field", ["site", "hub_node", "zone"])
    @pytest.mark.parametrize("value", ["", "Parking Nord", "-cam", "cam/01", "a" * 64])
    def test_rejects_malformed_identifiers(self, field: str, value: str) -> None:
        with pytest.raises(InvalidAlert, match=field):
            an_alert(**{field: value})

    def test_rejects_a_malformed_camera(self) -> None:
        with pytest.raises(InvalidAlert, match="cameras"):
            an_alert(cameras=("Cam 01",))

    def test_rejects_naive_detected_at(self) -> None:
        with pytest.raises(InvalidAlert, match="detected_at"):
            an_alert(detected_at=datetime(2026, 11, 1, 12, 0, 0))

    def test_rejects_non_utc_detected_at(self) -> None:
        paris = timezone(timedelta(hours=1))
        with pytest.raises(InvalidAlert, match="detected_at"):
            an_alert(detected_at=datetime(2026, 11, 1, 13, 0, 0, tzinfo=paris))

    @pytest.mark.parametrize("keys", [(), ("a", "b", "c", "d"), ("",)])
    def test_needs_one_to_three_keyframes(self, keys: tuple[str, ...]) -> None:
        with pytest.raises(InvalidAlert, match="keyframe"):
            an_alert(keyframe_keys=keys)


class TestKeyframe:
    def test_accepts_a_small_jpeg(self) -> None:
        validate_photo(JPEG)

    def test_rejects_non_jpeg(self) -> None:
        with pytest.raises(InvalidAlert, match="JPEG"):
            validate_photo(b"\x89PNG\r\n\x1a\n")

    def test_accepts_an_image_at_the_size_limit(self) -> None:
        validate_photo(JPEG[:3] + b"\x00" * (MAX_PHOTO_BYTES - 3))

    def test_rejects_an_image_over_150_kb(self) -> None:
        with pytest.raises(InvalidAlert, match="maximum"):
            validate_photo(JPEG[:3] + b"\x00" * (MAX_PHOTO_BYTES - 2))

    def test_keyframe_key_groups_by_site_and_alert(self) -> None:
        alert = an_alert()

        key = keyframe_key_for("parking-nord", alert.event_id, 1)

        assert key == f"parking-nord/{alert.event_id}/keyframe-1.jpg"
