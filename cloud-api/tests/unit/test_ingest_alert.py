import pytest

from alerts_api.adapters.outbound.in_memory import InMemoryAlertRepository, InMemoryPhotoStorage
from alerts_api.application.ingest_alert import IngestAlert, IngestOutcome
from alerts_api.domain.alert import photo_key_for
from alerts_api.domain.errors import InvalidAlert
from tests.builders import DETECTED_AT, RECEIVED_AT, FixedClock, a_new_alert


@pytest.fixture
def repository() -> InMemoryAlertRepository:
    return InMemoryAlertRepository()


@pytest.fixture
def photos() -> InMemoryPhotoStorage:
    return InMemoryPhotoStorage()


@pytest.fixture
def ingest(repository: InMemoryAlertRepository, photos: InMemoryPhotoStorage) -> IngestAlert:
    return IngestAlert(repository, photos, FixedClock())


def test_stores_the_alert_and_its_photo(
    ingest: IngestAlert, repository: InMemoryAlertRepository, photos: InMemoryPhotoStorage
) -> None:
    new = a_new_alert()

    result = ingest(new)

    assert result.outcome is IngestOutcome.STORED
    stored = repository.get(new.event_id)
    assert stored is not None
    assert stored.photo_key == photo_key_for(new.site, new.camera_id, new.event_id)
    assert photos.load(stored.photo_key) == new.photo


def test_keeps_the_fog_detection_time_and_records_the_arrival_time(
    ingest: IngestAlert, repository: InMemoryAlertRepository
) -> None:
    new = a_new_alert()

    ingest(new)

    stored = repository.get(new.event_id)
    assert stored is not None
    assert stored.detected_at == DETECTED_AT
    assert stored.received_at == RECEIVED_AT


def test_ignores_an_event_id_already_received(
    ingest: IngestAlert, repository: InMemoryAlertRepository
) -> None:
    first = a_new_alert(label="person")
    replay = a_new_alert(event_id=first.event_id, label="car")
    ingest(first)

    result = ingest(replay)

    assert result.outcome is IngestOutcome.DUPLICATE
    stored = repository.get(first.event_id)
    assert stored is not None
    assert stored.label == "person"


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


def test_rejects_an_invalid_alert_without_storing_its_photo(
    ingest: IngestAlert, repository: InMemoryAlertRepository, photos: InMemoryPhotoStorage
) -> None:
    new = a_new_alert(label="dog")

    with pytest.raises(InvalidAlert):
        ingest(new)

    assert repository.get(new.event_id) is None
    assert photo_key_for(new.site, new.camera_id, new.event_id) not in photos


def test_rejects_a_photo_that_is_not_a_jpeg(
    ingest: IngestAlert, repository: InMemoryAlertRepository
) -> None:
    new = a_new_alert(photo=b"not a jpeg")

    with pytest.raises(InvalidAlert, match="JPEG"):
        ingest(new)

    assert repository.get(new.event_id) is None
