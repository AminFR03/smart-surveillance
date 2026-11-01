from datetime import timedelta
from uuid import uuid4

import pytest

from alerts_api.adapters.outbound.in_memory import InMemoryAlertRepository, InMemoryPhotoStorage
from alerts_api.application.get_alert import GetAlert, GetAlertPhoto
from alerts_api.application.list_alerts import MAX_PAGE_SIZE, ListAlerts
from alerts_api.domain.errors import AlertNotFound, InvalidQuery
from alerts_api.domain.ports import AlertQuery
from tests.builders import DETECTED_AT, JPEG, an_alert


@pytest.fixture
def repository() -> InMemoryAlertRepository:
    return InMemoryAlertRepository()


@pytest.fixture
def list_alerts(repository: InMemoryAlertRepository) -> ListAlerts:
    return ListAlerts(repository)


class TestListAlerts:
    def test_returns_most_recent_first(
        self, repository: InMemoryAlertRepository, list_alerts: ListAlerts
    ) -> None:
        older = an_alert(detected_at=DETECTED_AT - timedelta(minutes=5))
        newer = an_alert(detected_at=DETECTED_AT)
        repository.add(older)
        repository.add(newer)

        page = list_alerts(AlertQuery())

        assert [a.event_id for a in page.items] == [newer.event_id, older.event_id]
        assert page.total == 2

    def test_filters_by_site_camera_and_label(
        self, repository: InMemoryAlertRepository, list_alerts: ListAlerts
    ) -> None:
        wanted = an_alert(site="parking-nord", camera_id="cam-02", label="car")
        repository.add(wanted)
        repository.add(an_alert(site="entree", camera_id="cam-02", label="car"))
        repository.add(an_alert(site="parking-nord", camera_id="cam-01", label="car"))
        repository.add(an_alert(site="parking-nord", camera_id="cam-02", label="person"))

        page = list_alerts(AlertQuery(site="parking-nord", camera_id="cam-02", label="car"))

        assert [a.event_id for a in page.items] == [wanted.event_id]

    def test_filters_by_detection_interval_inclusive(
        self, repository: InMemoryAlertRepository, list_alerts: ListAlerts
    ) -> None:
        for minutes in range(5):
            repository.add(an_alert(detected_at=DETECTED_AT + timedelta(minutes=minutes)))

        page = list_alerts(
            AlertQuery(
                detected_from=DETECTED_AT + timedelta(minutes=1),
                detected_to=DETECTED_AT + timedelta(minutes=3),
            )
        )

        assert page.total == 3

    def test_paginates_with_limit_and_offset(
        self, repository: InMemoryAlertRepository, list_alerts: ListAlerts
    ) -> None:
        alerts = [an_alert(detected_at=DETECTED_AT + timedelta(seconds=i)) for i in range(5)]
        for alert in alerts:
            repository.add(alert)

        page = list_alerts(AlertQuery(limit=2, offset=2))

        assert [a.event_id for a in page.items] == [alerts[2].event_id, alerts[1].event_id]
        assert page.total == 5

    @pytest.mark.parametrize(
        "query",
        [
            AlertQuery(limit=0),
            AlertQuery(limit=MAX_PAGE_SIZE + 1),
            AlertQuery(offset=-1),
            AlertQuery(label="dog"),
            AlertQuery(detected_from=DETECTED_AT, detected_to=DETECTED_AT - timedelta(seconds=1)),
        ],
    )
    def test_rejects_inconsistent_queries(self, list_alerts: ListAlerts, query: AlertQuery) -> None:
        with pytest.raises(InvalidQuery):
            list_alerts(query)


class TestGetAlert:
    def test_returns_the_alert(self, repository: InMemoryAlertRepository) -> None:
        alert = an_alert()
        repository.add(alert)

        assert GetAlert(repository)(alert.event_id) == alert

    def test_raises_when_unknown(self, repository: InMemoryAlertRepository) -> None:
        with pytest.raises(AlertNotFound):
            GetAlert(repository)(uuid4())


class TestGetAlertPhoto:
    def test_returns_content_when_storage_has_no_links(
        self, repository: InMemoryAlertRepository
    ) -> None:
        photos = InMemoryPhotoStorage()
        alert = an_alert()
        repository.add(alert)
        photos.save(alert.photo_key, JPEG)

        photo = GetAlertPhoto(repository, photos)(alert.event_id)

        assert photo.content == JPEG
        assert photo.url is None

    def test_returns_a_temporary_link_when_storage_provides_one(
        self, repository: InMemoryAlertRepository
    ) -> None:
        class LinkingStorage(InMemoryPhotoStorage):
            def temporary_url(self, key: str) -> str | None:
                return f"https://minio.example/{key}?sig=abc"

        alert = an_alert()
        repository.add(alert)

        photo = GetAlertPhoto(repository, LinkingStorage())(alert.event_id)

        assert photo.url == f"https://minio.example/{alert.photo_key}?sig=abc"
        assert photo.content is None

    def test_raises_when_alert_unknown(self, repository: InMemoryAlertRepository) -> None:
        with pytest.raises(AlertNotFound):
            GetAlertPhoto(repository, InMemoryPhotoStorage())(uuid4())
