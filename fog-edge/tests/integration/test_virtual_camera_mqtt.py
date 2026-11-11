"""Bout en bout : vidéo → pipeline caméra → vrai broker Mosquitto → message conforme au contrat.

Seul le détecteur est factice (YOLO n'est pas installé en CI) : la source OpenCV, le cas
d'usage ProcessFrame, l'adaptateur MQTT et la boucle run_pipeline sont les vrais.
"""

import json
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

cv2 = pytest.importorskip("cv2")
paho = pytest.importorskip("paho.mqtt.client")

from jsonschema import Draft7Validator  # noqa: E402
from paho.mqtt.enums import CallbackAPIVersion  # noqa: E402

from fog_edge.adapters.fakes import (  # noqa: E402
    FakeLocalAlarm,
    FakeMetricsCollector,
    FakeTracker,
)
from fog_edge.adapters.mqtt_publisher import MqttPublisher  # noqa: E402
from fog_edge.adapters.opencv_source import OpenCVSource  # noqa: E402
from fog_edge.application.process_frame import ProcessFrameUseCase  # noqa: E402
from fog_edge.domain.detection import BBox, Track  # noqa: E402
from fog_edge.domain.ring_buffer import RingBuffer  # noqa: E402
from fog_edge.domain.trigger import PoseTrigger  # noqa: E402
from fog_edge.domain.zones import ZoneChecker  # noqa: E402
from fog_edge.main import CameraPipeline, run_pipeline  # noqa: E402
from tests.unit.test_opencv_source import make_video  # noqa: E402

pytestmark = pytest.mark.integration

CONTRACT = Path(__file__).resolve().parents[3] / "contracts" / "track-event.schema.json"
TOPIC = "surveillance/parking-nord/cam-01/tracks"


def _docker_available() -> bool:
    try:
        import docker

        docker.from_env().ping()
    except Exception:
        return False
    return True


@pytest.fixture(scope="module")
def broker() -> Iterator[tuple[str, int]]:
    if not _docker_available():
        pytest.skip("Docker is not running")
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


def subscribe(host: str, port: int, received: list[dict[str, Any]]) -> Any:
    ready = threading.Event()
    client = paho.Client(callback_api_version=CallbackAPIVersion.VERSION2)
    client.on_connect = lambda c, *_: (c.subscribe(TOPIC, qos=0), ready.set())
    client.on_message = lambda _c, _u, msg: received.append(json.loads(msg.payload))
    client.connect(host, port)
    client.loop_start()
    assert ready.wait(10)
    time.sleep(0.3)
    return client


def test_a_virtual_camera_publishes_contract_compliant_tracks(
    broker: tuple[str, int], tmp_path: Path
) -> None:
    host, port = broker
    received: list[dict[str, Any]] = []
    listener = subscribe(host, port, received)

    person = Track(
        track_id=12, label="person", bbox=BBox(120, 80, 340, 460), confidence=0.87
    )
    car = Track(track_id=3, label="car", bbox=BBox(400, 200, 900, 480), confidence=0.93)
    publisher = MqttPublisher(
        host=host, port=port, site="parking-nord", camera_id="cam-01", fog_node="edge-1"
    )
    metrics = FakeMetricsCollector()
    pipeline = CameraPipeline(
        camera_id="cam-01",
        video_source=OpenCVSource(
            f"file:{make_video(tmp_path / 'cam01.mp4')}", fps_limit=5
        ),
        publisher=publisher,
        process_frame=ProcessFrameUseCase(
            camera_id="cam-01",
            tracker=FakeTracker(tracks_sequence=[[person, car]] * 10),
            track_publisher=publisher,
            candidate_publisher=publisher,
            pose_estimator=None,
            ring_buffer=RingBuffer(max_seconds=10.0),
            pose_trigger=PoseTrigger(pose_window_s=3.0),
            zone_checker=ZoneChecker(zones=[]),
            local_alarm=FakeLocalAlarm(),
            metrics=metrics,
        ),
        metrics=metrics,
    )

    try:
        assert run_pipeline(pipeline, mqtt_wait_s=10) == 0
        deadline = time.monotonic() + 5
        while len(received) < 4 and time.monotonic() < deadline:
            time.sleep(0.1)
    finally:
        listener.loop_stop()
        listener.disconnect()

    assert 4 <= len(received) <= 6  # 1 s de vidéo à 5 i/s
    validator = Draft7Validator(json.loads(CONTRACT.read_text(encoding="utf-8")))
    for message in received:
        validator.validate(message)
    assert received[0]["camera_id"] == "cam-01"
    assert received[0]["tracks"][0] == {
        "track_id": 12,
        "label": "person",
        "bbox": [120.0, 80.0, 340.0, 460.0],
        "confidence": 0.87,
    }
