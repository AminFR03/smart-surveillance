import json
from uuid import UUID

import pytest

from alerts_api.adapters.inbound.mqtt.subscriber import AlertMessageHandler, MessageOutcome
from alerts_api.adapters.outbound.in_memory import InMemoryAlertRepository, InMemoryPhotoStorage
from alerts_api.container import Services
from tests.builders import FixedClock, an_event_payload

TOPIC = "surveillance/parking-nord/cam-01/alerts"


@pytest.fixture
def handler(services: Services) -> AlertMessageHandler:
    return AlertMessageHandler(services)


def encode(payload: dict[str, object]) -> bytes:
    return json.dumps(payload).encode()


def test_stores_a_valid_message(
    handler: AlertMessageHandler, repository: InMemoryAlertRepository
) -> None:
    payload = an_event_payload()

    outcome = handler.handle(TOPIC, encode(payload))

    assert outcome is MessageOutcome.STORED
    assert repository.exists(UUID(payload["event_id"]))


def test_ignores_a_replayed_message(handler: AlertMessageHandler, services: Services) -> None:
    message = encode(an_event_payload())
    handler.handle(TOPIC, message)

    outcome = handler.handle(TOPIC, message)

    assert outcome is MessageOutcome.DUPLICATE
    assert 'alerts_duplicate_total{source="mqtt"} 1.0' in services.metrics.render().decode()


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        b"{}",
        encode(an_event_payload(schema_version=2)),
        encode(an_event_payload(label="dog")),
        encode(an_event_payload(photo_jpeg_base64="iVBORw0KGgo=")),
    ],
    ids=["broken-json", "empty-object", "wrong-version", "unknown-label", "not-a-jpeg"],
)
def test_rejects_invalid_messages_without_raising(
    handler: AlertMessageHandler, services: Services, payload: bytes
) -> None:
    assert handler.handle(TOPIC, payload) is MessageOutcome.REJECTED
    assert 'alerts_rejected_total{source="mqtt"} 1.0' in services.metrics.render().decode()


def test_rejects_a_message_published_on_another_camera_topic(
    handler: AlertMessageHandler, repository: InMemoryAlertRepository
) -> None:
    payload = an_event_payload(camera_id="cam-01")

    outcome = handler.handle("surveillance/parking-nord/cam-99/alerts", encode(payload))

    assert outcome is MessageOutcome.REJECTED
    assert not repository.exists(UUID(payload["event_id"]))


def test_reports_failure_when_storage_is_down(photos: InMemoryPhotoStorage) -> None:
    class DownRepository(InMemoryAlertRepository):
        def exists(self, event_id: UUID) -> bool:
            raise ConnectionError("postgres down")

    handler = AlertMessageHandler(Services.build(DownRepository(), photos, FixedClock()))

    assert handler.handle(TOPIC, encode(an_event_payload())) is MessageOutcome.FAILED
