import pytest

from alerts_api.adapters.outbound.in_memory import InMemoryAlertRepository, InMemoryPhotoStorage
from alerts_api.application.ingest_alert import IngestAlert, IngestOutcome
from alerts_api.domain.alert import keyframe_key_for
from alerts_api.domain.errors import InvalidAlert
from tests.builders import DETECTED_AT, JPEG, RECEIVED_AT, FixedClock, a_new_alert


@pytest.fixture
def repository() -> InMemoryAlertRepository:
    return InMemoryAlertRepository()


@pytest.fixture
def photos() -> InMemoryPhotoStorage:
    return InMemoryPhotoStorage()


@pytest.fixture
def ingest(repository: InMemoryAlertRepository, photos: InMemoryPhotoStorage) -> IngestAlert:
    return IngestAlert(repository, photos, FixedClock())


def test_stores_the_alert_and_its_keyframes(
    ingest: IngestAlert, repository: InMemoryAlertRepository, photos: InMemoryPhotoStorage
) -> None:
    second = JPEG + b"\x01"
    new = a_new_alert(keyframes=[JPEG, second])

    result = ingest(new)

    assert result.outcome is IngestOutcome.STORED
    stored = repository.get(new.event_id)
    assert stored is not None
    assert stored.keyframe_keys == (
        keyframe_key_for(new.site, new.event_id, 0),
        keyframe_key_for(new.site, new.event_id, 1),
    )
    assert [photos.load(key) for key in stored.keyframe_keys] == [JPEG, second]


def test_keeps_the_hub_fields_unchanged(
    ingest: IngestAlert, repository: InMemoryAlertRepository
) -> None:
    new = a_new_alert()

    ingest(new)

    stored = repository.get(new.event_id)
    assert stored is not None
    assert (stored.event_type, stored.severity, stored.score) == ("loitering", "suspect", 35)
    assert stored.reasons == ("loitering_near_car", "night")
    assert stored.cameras == ("cam-01", "cam-02")
    assert stored.track_ids == (12,)
    assert stored.zone == "zone-b"
    assert stored.clip_available is False


def test_keeps_the_fog_detection_time_and_records_the_arrival_time(
    ingest: IngestAlert, repository: InMemoryAlertRepository
) -> None:
    new = a_new_alert()

    ingest(new)

    stored = repository.get(new.event_id)
    assert stored is not None
    assert stored.detected_at == DETECTED_AT
    assert stored.received_at == RECEIVED_AT


def test_never_changes_an_alert_already_received(
    ingest: IngestAlert, repository: InMemoryAlertRepository
) -> None:
    first = a_new_alert(score=35, severity="suspect")
    worse = a_new_alert(event_id=first.event_id, score=75, severity="critical")
    ingest(first)

    result = ingest(worse)

    assert result.outcome is IngestOutcome.DUPLICATE
    stored = repository.get(first.event_id)
    assert stored is not None
    assert stored.severity == "suspect"


def test_reports_duplicate_when_the_repository_wins_a_race(
    photos: InMemoryPhotoStorage,
) -> None:
    class RacingRepository(InMemoryAlertRepository):
        def exists(self, event_id: object) -> bool:
            return False

        def add(self, alert: object) -> bool:
            return False

    ingest = IngestAlert(RacingRepository(), photos, FixedClock())

    assert ingest(a_new_alert()).outcome is IngestOutcome.DUPLICATE


def test_rejects_an_invalid_alert_without_storing_its_keyframes(
    ingest: IngestAlert, repository: InMemoryAlertRepository, photos: InMemoryPhotoStorage
) -> None:
    new = a_new_alert(severity="critical")  # score 35 : la gravité devrait être suspect

    with pytest.raises(InvalidAlert):
        ingest(new)

    assert repository.get(new.event_id) is None
    assert keyframe_key_for(new.site, new.event_id, 0) not in photos


def test_rejects_a_keyframe_that_is_not_a_jpeg_without_storing_any(
    ingest: IngestAlert, repository: InMemoryAlertRepository, photos: InMemoryPhotoStorage
) -> None:
    new = a_new_alert(keyframes=[JPEG, b"not a jpeg"])

    with pytest.raises(InvalidAlert, match="JPEG"):
        ingest(new)

    assert repository.get(new.event_id) is None
    assert keyframe_key_for(new.site, new.event_id, 0) not in photos
