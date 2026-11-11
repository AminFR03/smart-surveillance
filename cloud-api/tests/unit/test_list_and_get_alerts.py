from datetime import timedelta
from typing import Any
from uuid import uuid4

import pytest

from alerts_api.adapters.outbound.in_memory import InMemoryAlertRepository, InMemoryPhotoStorage
from alerts_api.application.get_alert import GetAlert, GetKeyframe
from alerts_api.application.list_alerts import MAX_PAGE_SIZE, ListAlerts
from alerts_api.domain.alert import Alert
from alerts_api.domain.errors import AlertNotFound, InvalidQuery, KeyframeNotFound
from alerts_api.domain.ports import AlertQuery
from tests.builders import DETECTED_AT, JPEG, an_alert


@pytest.fixture
def repository() -> InMemoryAlertRepository:
    return InMemoryAlertRepository()


@pytest.fixture
def list_alerts(repository: InMemoryAlertRepository) -> ListAlerts:
    return ListAlerts(repository)


def critical_fight(**overrides: Any) -> Alert:
    fight: dict[str, Any] = {
        "event_type": "violence",
        "severity": "critical",
        "score": 65,
        "reasons": ("fight", "night"),
    }
    return an_alert(**(fight | overrides))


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

    def test_filters_by_site_type_severity_and_zone(
        self, repository: InMemoryAlertRepository, list_alerts: ListAlerts
    ) -> None:
        wanted = critical_fight(zone="zone-a")
        repository.add(wanted)
        repository.add(critical_fight(zone="zone-b"))
        repository.add(critical_fight(zone="zone-a", site="entree"))
        repository.add(an_alert(zone="zone-a"))

        page = list_alerts(
            AlertQuery(
                site="parking-nord", event_type="violence", severity="critical", zone="zone-a"
            )
        )

        assert [a.event_id for a in page.items] == [wanted.event_id]

    def test_finds_alerts_seen_by_a_camera(
        self, repository: InMemoryAlertRepository, list_alerts: ListAlerts
    ) -> None:
        both = an_alert(cameras=("cam-01", "cam-02"))
        only_third = an_alert(cameras=("cam-03",))
        repository.add(both)
        repository.add(only_third)

        page = list_alerts(AlertQuery(camera_id="cam-02"))

        assert [a.event_id for a in page.items] == [both.event_id]

    def test_filters_by_minimum_score_inclusive(
        self, repository: InMemoryAlertRepository, list_alerts: ListAlerts
    ) -> None:
        repository.add(an_alert(score=20, severity="info", reasons=("loitering_near_car",)))
        at_limit = an_alert(score=35)
        repository.add(at_limit)

        page = list_alerts(AlertQuery(min_score=35))

        assert [a.event_id for a in page.items] == [at_limit.event_id]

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
            AlertQuery(event_type="theft"),
            AlertQuery(severity="high"),
            AlertQuery(min_score=101),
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


class TestGetKeyframe:
    def test_returns_content_when_storage_has_no_links(
        self, repository: InMemoryAlertRepository
    ) -> None:
        photos = InMemoryPhotoStorage()
        alert = an_alert()
        repository.add(alert)
        photos.save(alert.keyframe_keys[0], JPEG)

        image = GetKeyframe(repository, photos)(alert.event_id, 0)

        assert image.content == JPEG
        assert image.url is None

    def test_returns_a_temporary_link_when_storage_provides_one(
        self, repository: InMemoryAlertRepository
    ) -> None:
        class LinkingStorage(InMemoryPhotoStorage):
            def temporary_url(self, key: str) -> str | None:
                return f"https://minio.example/{key}?sig=abc"

        alert = an_alert()
        repository.add(alert)

        image = GetKeyframe(repository, LinkingStorage())(alert.event_id, 0)

        assert image.url == f"https://minio.example/{alert.keyframe_keys[0]}?sig=abc"
        assert image.content is None

    def test_raises_when_alert_unknown(self, repository: InMemoryAlertRepository) -> None:
        with pytest.raises(AlertNotFound):
            GetKeyframe(repository, InMemoryPhotoStorage())(uuid4(), 0)

    def test_raises_when_the_alert_has_fewer_keyframes(
        self, repository: InMemoryAlertRepository
    ) -> None:
        alert = an_alert()
        repository.add(alert)

        with pytest.raises(KeyframeNotFound):
            GetKeyframe(repository, InMemoryPhotoStorage())(alert.event_id, 1)
