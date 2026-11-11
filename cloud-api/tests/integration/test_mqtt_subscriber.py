import json
import time
from collections.abc import Callable, Iterator
from uuid import UUID

import paho.mqtt.client as mqtt
import pytest
from paho.mqtt.enums import CallbackAPIVersion

from alerts_api.adapters.inbound.mqtt.subscriber import AlertMessageHandler, MqttAlertSubscriber
from alerts_api.adapters.outbound.in_memory import InMemoryAlertRepository
from alerts_api.config import Settings
from alerts_api.container import Services
from tests.builders import an_event_payload


@pytest.fixture(scope="module")
def broker() -> Iterator[tuple[str, int]]:
    from testcontainers.core.container import DockerContainer
    from testcontainers.core.waiting_utils import wait_for_logs

    container = (
        DockerContainer("eclipse-mosquitto:2.0.20")
        .with_command("mosquitto -c /mosquitto-no-auth.conf")
        .with_exposed_ports(1883)
    )
    with container:
        wait_for_logs(container, "running", timeout=30)
        yield container.get_container_host_ip(), int(container.get_exposed_port(1883))


def publish(host: str, port: int, topic: str, payload: dict[str, object]) -> None:
    client = mqtt.Client(callback_api_version=CallbackAPIVersion.VERSION2)
    client.connect(host, port)
    client.loop_start()
    client.publish(topic, json.dumps(payload), qos=1).wait_for_publish(timeout=5)
    client.loop_stop()
    client.disconnect()


def wait_until(condition: Callable[[], bool], timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.1)
    return False


def test_an_alert_published_by_the_fog_reaches_the_repository(
    broker: tuple[str, int], services: Services, repository: InMemoryAlertRepository
) -> None:
    host, port = broker
    settings = Settings(mqtt_enabled=True, mqtt_host=host, mqtt_port=port)
    subscriber = MqttAlertSubscriber(settings, AlertMessageHandler(services))
    subscriber.start()
    try:
        time.sleep(1)  # laisser l'abonnement s'établir
        payload = an_event_payload()
        publish(host, port, "surveillance/parking-nord/cam-01/alerts", payload)
        publish(host, port, "surveillance/parking-nord/cam-01/alerts", payload)

        assert wait_until(lambda: repository.exists(UUID(payload["event_id"])))
        assert wait_until(
            lambda: 'alerts_duplicate_total{source="mqtt"} 1.0'
            in services.metrics.render().decode()
        )
    finally:
        subscriber.stop()
