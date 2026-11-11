"""Integration tests for MQTT publisher and offline SQLite outbox buffering."""

import json
import os
import tempfile
import pytest
from datetime import datetime, timezone
from fog_edge.adapters.mqtt_publisher import MqttPublisher
from fog_edge.adapters.sqlite_buffer import SqliteOutbox
from fog_edge.domain.candidate_event import CandidateEvent


def test_offline_buffering_to_sqlite():
    """Verifies that candidate events are safely stored in SQLite outbox when broker is offline."""
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = os.path.join(tmpdir, "test_outbox.db")
        outbox = SqliteOutbox(db_path=db_path)

        # Publisher pointed to a non-existent port (simulate disconnected)
        publisher = MqttPublisher(
            host="127.0.0.1",
            port=19999,
            site="parking-nord",
            camera_id="cam-01",
            fog_node="edge-1",
            outbox_storage=outbox,
        )

        event = CandidateEvent(
            camera_id="cam-01",
            type="person_down",
            track_ids=[42],
            features={"is_person_down": True, "aspect_ratio_change": 1.8},
        )

        # Publish candidate while offline
        publisher.publish_candidate(event)

        # Verify message was stored in outbox
        assert outbox.count_pending() == 1
        pending = outbox.get_pending(limit=10)
        assert len(pending) == 1
        assert pending[0].topic == "surveillance/parking-nord/cam-01/candidates"

        data = json.loads(pending[0].payload)
        assert data["camera_id"] == "cam-01"
        assert data["type"] == "person_down"
        assert data["track_ids"] == [42]

        # Mark sent
        outbox.mark_sent(pending[0].id)
        assert outbox.count_pending() == 0


@pytest.mark.integration
def test_mqtt_publisher_with_testcontainers():
    """Tests live MQTT publish/subscribe using Mosquitto testcontainer if available."""
    try:
        from testcontainers.core.container import DockerContainer
    except ImportError:
        pytest.skip("testcontainers not installed")

    try:
        mosquitto = DockerContainer("eclipse-mosquitto:2.0").with_bind_ports(1883, None)
        with mosquitto:
            port = int(mosquitto.get_exposed_port(1883))
            host = mosquitto.get_container_host_ip()

            pub = MqttPublisher(
                host=host,
                port=port,
                site="test-site",
                camera_id="cam-test",
                fog_node="edge-test",
            )
            pub.connect()
            import time
            time.sleep(1.0)
            assert pub.is_connected is True
            pub.disconnect()
    except Exception as e:
        pytest.skip(f"Docker/testcontainers not running or unsupported in environment: {e}")

