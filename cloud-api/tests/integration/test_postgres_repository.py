from datetime import timedelta
from uuid import uuid4

from sqlalchemy import Engine

from alerts_api.adapters.outbound.postgres_repository import PostgresAlertRepository
from alerts_api.domain.ports import AlertQuery
from tests.builders import DETECTED_AT, an_alert


def test_round_trips_an_alert(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)
    alert = an_alert()

    assert repository.add(alert) is True

    assert repository.get(alert.event_id) == alert
    assert repository.exists(alert.event_id)


def test_refuses_a_second_alert_with_the_same_event_id(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)
    alert = an_alert(label="person")
    repository.add(alert)

    assert repository.add(an_alert(event_id=alert.event_id, label="car")) is False

    stored = repository.get(alert.event_id)
    assert stored is not None
    assert stored.label == "person"


def test_returns_none_for_an_unknown_alert(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)

    assert repository.get(uuid4()) is None
    assert repository.exists(uuid4()) is False


def test_searches_with_filters_order_and_pagination(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)
    matching = [
        an_alert(site="entree", label="car", detected_at=DETECTED_AT + timedelta(minutes=i))
        for i in range(4)
    ]
    for alert in matching:
        repository.add(alert)
    repository.add(an_alert(site="entree", label="person"))
    repository.add(an_alert(site="parking-nord", label="car"))

    page = repository.search(
        AlertQuery(
            site="entree",
            label="car",
            detected_from=DETECTED_AT + timedelta(minutes=1),
            detected_to=DETECTED_AT + timedelta(minutes=3),
            limit=2,
            offset=0,
        )
    )

    assert page.total == 3
    assert [a.event_id for a in page.items] == [matching[3].event_id, matching[2].event_id]


def test_ping_succeeds(clean_engine: Engine) -> None:
    PostgresAlertRepository(clean_engine).ping()
