from datetime import datetime, timedelta, timezone

import pytest

from alerts_api.domain.alert import (
    ALLOWED_LABELS,
    MAX_PHOTO_BYTES,
    BoundingBox,
    photo_key_for,
    validate_photo,
)
from alerts_api.domain.errors import InvalidAlert
from tests.builders import JPEG, an_alert


class TestAlert:
    def test_a_valid_alert_is_created(self) -> None:
        alert = an_alert()

        assert alert.label == "person"
        assert alert.bbox.as_list() == [120, 80, 340, 460]

    @pytest.mark.parametrize("label", sorted(ALLOWED_LABELS))
    def test_accepts_every_allowed_label(self, label: str) -> None:
        assert an_alert(label=label).label == label

    @pytest.mark.parametrize("label", ["dog", "Person", ""])
    def test_rejects_unknown_label(self, label: str) -> None:
        with pytest.raises(InvalidAlert, match="label"):
            an_alert(label=label)

    @pytest.mark.parametrize("confidence", [0.0, 0.5, 1.0])
    def test_accepts_confidence_between_zero_and_one(self, confidence: float) -> None:
        assert an_alert(confidence=confidence).confidence == confidence

    @pytest.mark.parametrize("confidence", [-0.01, 1.01])
    def test_rejects_confidence_out_of_range(self, confidence: float) -> None:
        with pytest.raises(InvalidAlert, match="confidence"):
            an_alert(confidence=confidence)

    @pytest.mark.parametrize("field", ["site", "camera_id", "fog_node"])
    @pytest.mark.parametrize("value", ["", "Parking Nord", "-cam", "cam/01", "a" * 64])
    def test_rejects_malformed_identifiers(self, field: str, value: str) -> None:
        with pytest.raises(InvalidAlert, match=field):
            an_alert(**{field: value})

    def test_rejects_naive_detected_at(self) -> None:
        with pytest.raises(InvalidAlert, match="detected_at"):
            an_alert(detected_at=datetime(2026, 11, 1, 12, 0, 0))

    def test_rejects_non_utc_detected_at(self) -> None:
        paris = timezone(timedelta(hours=1))
        with pytest.raises(InvalidAlert, match="detected_at"):
            an_alert(detected_at=datetime(2026, 11, 1, 13, 0, 0, tzinfo=paris))

    def test_rejects_empty_photo_key(self) -> None:
        with pytest.raises(InvalidAlert, match="photo_key"):
            an_alert(photo_key="")


class TestBoundingBox:
    def test_round_trips_through_a_list(self) -> None:
        assert BoundingBox.from_list([1, 2, 3, 4]).as_list() == [1, 2, 3, 4]

    @pytest.mark.parametrize("values", [[1, 2, 3], [1, 2, 3, 4, 5]])
    def test_requires_exactly_four_values(self, values: list[int]) -> None:
        with pytest.raises(InvalidAlert, match="4 values"):
            BoundingBox.from_list(values)

    def test_rejects_negative_coordinates(self) -> None:
        with pytest.raises(InvalidAlert, match="non-negative"):
            BoundingBox(-1, 0, 10, 10)

    @pytest.mark.parametrize("values", [(10, 0, 10, 5), (0, 5, 10, 5), (10, 0, 5, 5)])
    def test_rejects_empty_or_inverted_box(self, values: tuple[int, int, int, int]) -> None:
        with pytest.raises(InvalidAlert, match="x1 < x2"):
            BoundingBox(*values)


class TestPhoto:
    def test_accepts_a_small_jpeg(self) -> None:
        validate_photo(JPEG)

    def test_rejects_non_jpeg(self) -> None:
        with pytest.raises(InvalidAlert, match="JPEG"):
            validate_photo(b"\x89PNG\r\n\x1a\n")

    def test_accepts_photo_at_the_size_limit(self) -> None:
        validate_photo(JPEG[:3] + b"\x00" * (MAX_PHOTO_BYTES - 3))

    def test_rejects_photo_over_150_kb(self) -> None:
        with pytest.raises(InvalidAlert, match="maximum"):
            validate_photo(JPEG[:3] + b"\x00" * (MAX_PHOTO_BYTES - 2))

    def test_photo_key_groups_by_site_and_camera(self) -> None:
        alert = an_alert()

        key = photo_key_for("parking-nord", "cam-01", alert.event_id)

        assert key == f"parking-nord/cam-01/{alert.event_id}.jpg"
