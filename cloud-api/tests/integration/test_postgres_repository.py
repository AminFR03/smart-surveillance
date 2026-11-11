from datetime import timedelta
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, inspect, text

from alerts_api.adapters.outbound.postgres_repository import PostgresAlertRepository
from alerts_api.domain.ports import AlertQuery
from tests.builders import DETECTED_AT, an_alert


def test_round_trips_an_alert(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)
    alert = an_alert()

    assert repository.add(alert) is True

    assert repository.get(alert.event_id) == alert
    assert repository.exists(alert.event_id)


def test_round_trips_an_alert_without_track_nor_zone(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)
    alert = an_alert(track_ids=(), zone=None)
    repository.add(alert)

    assert repository.get(alert.event_id) == alert


def test_refuses_a_second_alert_with_the_same_event_id(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)
    alert = an_alert(score=35, severity="suspect")
    repository.add(alert)

    assert repository.add(an_alert(event_id=alert.event_id, score=75, severity="critical")) is False

    stored = repository.get(alert.event_id)
    assert stored is not None
    assert stored.severity == "suspect"


def test_returns_none_for_an_unknown_alert(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)

    assert repository.get(uuid4()) is None
    assert repository.exists(uuid4()) is False


def test_searches_with_filters_order_and_pagination(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)
    fight = {"event_type": "violence", "severity": "critical", "score": 65, "reasons": ("fight",)}
    matching = [
        an_alert(
            **fight, site="entree", zone="zone-a", detected_at=DETECTED_AT + timedelta(minutes=i)
        )
        for i in range(4)
    ]
    for alert in matching:
        repository.add(alert)
    repository.add(an_alert(site="entree", zone="zone-a"))
    repository.add(an_alert(**fight, site="entree", zone="zone-b"))
    repository.add(an_alert(**fight, site="parking-nord", zone="zone-a"))

    page = repository.search(
        AlertQuery(
            site="entree",
            camera_id="cam-02",
            event_type="violence",
            severity="critical",
            zone="zone-a",
            min_score=65,
            detected_from=DETECTED_AT + timedelta(minutes=1),
            detected_to=DETECTED_AT + timedelta(minutes=3),
            limit=2,
            offset=0,
        )
    )

    assert page.total == 3
    assert [a.event_id for a in page.items] == [matching[3].event_id, matching[2].event_id]


def test_camera_filter_matches_any_camera_of_the_alert(clean_engine: Engine) -> None:
    repository = PostgresAlertRepository(clean_engine)
    seen_by_two = an_alert(cameras=("cam-01", "cam-03"))
    repository.add(seen_by_two)
    repository.add(an_alert(cameras=("cam-01",)))

    page = repository.search(AlertQuery(camera_id="cam-03"))

    assert [a.event_id for a in page.items] == [seen_by_two.event_id]


def test_ping_succeeds(clean_engine: Engine) -> None:
    PostgresAlertRepository(clean_engine).ping()


def test_migration_0002_keeps_v1_rows_and_can_be_reverted(
    postgres_engine: Engine, alembic_config: Config
) -> None:
    v1_id = uuid4()
    try:
        command.downgrade(alembic_config, "0001")
        with postgres_engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO alerts (event_id, site, camera_id, fog_node, label, confidence,"
                    " bbox, detected_at, received_at, photo_key) VALUES (:id, 'parking-nord',"
                    " 'cam-01', 'fog-1', 'person', 0.9, '{1,2,3,4}', now(), now(), 'k.jpg')"
                ),
                {"id": v1_id},
            )

        command.upgrade(alembic_config, "head")

        with postgres_engine.connect() as connection:
            kept = connection.execute(
                text("SELECT count(*) FROM alerts_v1 WHERE event_id = :id"), {"id": v1_id}
            ).scalar_one()
        assert kept == 1
        assert "hub_node" in {c["name"] for c in inspect(postgres_engine).get_columns("alerts")}
    finally:
        command.upgrade(alembic_config, "head")
        with postgres_engine.begin() as connection:
            connection.execute(text("DELETE FROM alerts_v1 WHERE event_id = :id"), {"id": v1_id})
