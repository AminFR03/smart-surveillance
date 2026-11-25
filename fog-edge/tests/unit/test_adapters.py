"""Adaptateurs fog-edge sans broker ni caméra : outbox, alarmes, config, images, clips,
métriques, publication MQTT (client simulé), affichage."""

import base64
import json
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

import cv2
import numpy as np
import pytest

from fog_edge.adapters import local_alarm, opencv_display
from fog_edge.adapters.fakes import FakeMetricsCollector, InMemoryCandidatePublisher
from fog_edge.adapters.ffmpeg_clip_exporter import FfmpegClipExporter
from fog_edge.adapters.local_alarm import (
    ConsoleAlarm,
    GpioAlarm,
    ScreenAlarm,
    create_alarm,
)
from fog_edge.adapters.mqtt_publisher import MqttPublisher
from fog_edge.adapters.opencv_display import (
    MultiDisplay,
    OpenCVDisplay,
    annotate,
    load_restricted_polygons,
)
from fog_edge.adapters.sqlite_buffer import SqliteOutbox
from fog_edge.application.export_clip import ExportClipUseCase
from fog_edge.application.export_keyframes import (
    encode_frame_to_jpeg_base64,
    export_keyframes,
)
from fog_edge.application.publish_buffered import PublishBufferedUseCase
from fog_edge.config import EdgeConfig
from fog_edge.domain.detection import BBox, Frame, Track
from fog_edge.domain.ring_buffer import RingBuffer

T0 = datetime(2026, 11, 20, 14, 0, tzinfo=timezone.utc)


def jpeg(width: int = 64, height: int = 48) -> bytes:
    ok, buf = cv2.imencode(".jpg", np.full((height, width, 3), 120, dtype=np.uint8))
    assert ok
    return buf.tobytes()


def person(track_id: int = 1) -> Track:
    return Track(track_id, "person", BBox(x1=5, y1=5, x2=30, y2=40), 0.9)


# --------------------------------------------------------------------------- outbox


class TestSqliteOutbox:
    def test_fifo_mark_sent_and_purge(self, tmp_path: Path) -> None:
        outbox = SqliteOutbox(str(tmp_path / "data" / "outbox.db"))
        first = outbox.save("t/a", {"n": 1})
        outbox.save("t/b", {"n": 2}, qos=0)

        pending = outbox.get_pending()
        assert [json.loads(m.payload)["n"] for m in pending] == [1, 2]

        outbox.mark_sent(first)
        outbox.purge_sent(keep_latest=0)
        assert outbox.count_pending() == 1


class TestPublishBuffered:
    def test_replays_in_order_and_updates_the_gauge(self, tmp_path: Path) -> None:
        outbox = SqliteOutbox(str(tmp_path / "o.db"))
        outbox.save("t", {"type": "fast_arms"})
        outbox.save("t", {"type": "person_down"})
        publisher, metrics = InMemoryCandidatePublisher(), FakeMetricsCollector()

        sent = PublishBufferedUseCase(outbox, publisher, metrics).execute()

        assert sent == 2
        assert [c["type"] for c in publisher.published] == ["fast_arms", "person_down"]
        assert outbox.count_pending() == 0

    def test_stops_at_the_first_failure(self, tmp_path: Path) -> None:
        outbox = SqliteOutbox(str(tmp_path / "o.db"))
        outbox.save("t", {"n": 1})

        class Broken:
            def publish_candidate(self, event: Any) -> None:
                raise ConnectionError("broker down")

        sent = PublishBufferedUseCase(
            outbox, Broken(), FakeMetricsCollector()
        ).execute()

        assert sent == 0
        assert outbox.count_pending() == 1


# --------------------------------------------------------------------------- alarmes


class TestAlarms:
    def test_factory(self) -> None:
        assert isinstance(create_alarm("console"), ConsoleAlarm)
        assert isinstance(create_alarm(" GPIO "), GpioAlarm)
        assert isinstance(create_alarm("screen"), ScreenAlarm)

    def test_gpio_falls_back_to_the_console(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        alarm = GpioAlarm(pin=17)  # pas de Raspberry Pi ici

        alarm.trigger("test gpio")

        assert "test gpio" in capsys.readouterr().out

    def test_screen_alarm_shows_a_red_window(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        shown: list[Any] = []
        monkeypatch.setattr(cv2, "imshow", lambda name, img: shown.append(img.shape))
        monkeypatch.setattr(cv2, "waitKey", lambda ms: -1)
        monkeypatch.setattr(cv2, "destroyAllWindows", lambda: None)

        ScreenAlarm().trigger("bagarre cam-01")

        assert shown == [(300, 700, 3)]
        assert "bagarre cam-01" in capsys.readouterr().out

    def test_screen_alarm_never_crashes(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def boom(*_: Any) -> None:
            raise cv2.error("no gui")

        monkeypatch.setattr(cv2, "imshow", boom)
        alarm = ScreenAlarm()
        alarm.trigger("x")
        assert local_alarm.ConsoleAlarm is ConsoleAlarm


# --------------------------------------------------------------------------- config


class TestConfig:
    def test_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("CAMERA_ID", "cam-02")
        monkeypatch.setenv("POSE_ENABLED", "no")
        monkeypatch.setenv("FPS_LIMIT", "3")

        config = EdgeConfig.from_env()

        assert (config.camera_id, config.pose_enabled, config.fps_limit) == (
            "cam-02",
            False,
            3.0,
        )

    @pytest.mark.parametrize(
        "change,message",
        [
            ({"site": ""}, "SITE"),
            ({"camera_id": ""}, "CAMERA_ID"),
            ({"fog_node": ""}, "FOG_NODE"),
            ({"source": ""}, "SOURCE"),
            ({"fps_limit": 0}, "FPS_LIMIT"),
            ({"input_size": 500}, "INPUT_SIZE"),
            ({"confidence": 1.5}, "CONFIDENCE"),
            ({"buffer_seconds": 0.5}, "BUFFER_SECONDS"),
        ],
    )
    def test_invalid_values_are_explained(
        self, change: dict[str, Any], message: str
    ) -> None:
        values: dict[str, Any] = {
            "site": "s",
            "camera_id": "cam-01",
            "fog_node": "edge-1",
            "source": "file:x.mp4",
        }
        with pytest.raises(ValueError, match=message):
            EdgeConfig(**(values | change)).validate()


# --------------------------------------------------------------------------- images


class TestKeyframes:
    def test_resizes_and_stays_a_jpeg(self) -> None:
        wide = np.zeros((400, 1200, 3), dtype=np.uint8)
        tall = np.zeros((1200, 400, 3), dtype=np.uint8)

        for image in (wide, tall):
            data = base64.b64decode(
                encode_frame_to_jpeg_base64(image, max_dimension=300)
            )
            decoded = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
            assert max(decoded.shape[:2]) == 300

    def test_picks_at_most_three_frames(self) -> None:
        frames = [np.zeros((10, 10, 3), dtype=np.uint8)] * 7

        assert len(export_keyframes(frames)) == 3
        assert len(export_keyframes(frames[:2])) == 2
        assert export_keyframes([]) == []


# --------------------------------------------------------------------------- clips


def buffered(count: int = 4) -> RingBuffer:
    ring = RingBuffer(max_seconds=30, max_frames=100)
    for i in range(count):
        ring.push(T0 + timedelta(seconds=i), jpeg(), i)
    return ring


class TestClips:
    def test_opencv_export(self, tmp_path: Path) -> None:
        exporter = FfmpegClipExporter(fps=5)
        exporter.has_ffmpeg = False
        out = tmp_path / "clip.mp4"

        assert exporter.export(buffered().get_all_frames(), str(out)) == str(out)
        assert out.stat().st_size > 0

    def test_ffmpeg_failure_falls_back_to_opencv(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        def fail(cmd: list[str], **_: Any) -> None:
            raise subprocess.CalledProcessError(1, cmd, stderr=b"boom")

        monkeypatch.setattr(subprocess, "run", fail)
        exporter = FfmpegClipExporter(fps=5, max_size_mb=0.0)
        exporter.has_ffmpeg = True
        out = tmp_path / "clip.mp4"

        exporter.export(buffered().get_all_frames(), str(out))

        assert out.is_file()

    def test_ffmpeg_command(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls: list[list[str]] = []
        monkeypatch.setattr(subprocess, "run", lambda cmd, **_: calls.append(cmd))
        exporter = FfmpegClipExporter(fps=5)
        exporter.has_ffmpeg = True

        exporter.export(buffered().get_all_frames(), str(tmp_path / "c.mp4"))

        assert calls[0][0] == "ffmpeg" and "libx264" in calls[0]

    def test_empty_clip_is_refused(self) -> None:
        with pytest.raises(ValueError):
            FfmpegClipExporter().export([], "x.mp4")

    def test_use_case_exports_the_requested_window(self, tmp_path: Path) -> None:
        exported: list[int] = []

        class Exporter:
            def export(self, frames: Any, out_path: str) -> str:
                exported.append(len(frames))
                return out_path

        use_case = ExportClipUseCase(buffered(), Exporter(), output_dir=str(tmp_path))

        path = use_case.execute("r1", "e1", T0, T0 + timedelta(seconds=1))
        use_case.execute("r2", "e1", T0 + timedelta(hours=1), T0 + timedelta(hours=2))

        assert path is not None and path.endswith("clip_e1_r1.mp4")
        assert exported == [2, 4]  # fenêtre vide : on prend tout le tampon
        empty = ExportClipUseCase(RingBuffer(10, 10), Exporter(), str(tmp_path))
        assert empty.execute("r", "e", T0, T0) is None


# --------------------------------------------------------------------------- métriques


def test_prometheus_metrics() -> None:
    from prometheus_client import REGISTRY

    from fog_edge.metrics import EdgeMetrics

    metrics = EdgeMetrics(port=0)
    metrics.record_frame(42.0, 3)
    metrics.record_candidate("fast_arms")
    metrics.update_fps(4.5)
    metrics.set_mqtt_connected(True)
    metrics.set_source_up(True)
    metrics.set_outbox_size(2)
    metrics.record_pose_active_seconds(1.5)

    assert REGISTRY.get_sample_value("fps") == 4.5
    assert REGISTRY.get_sample_value("active_tracks") == 3


# --------------------------------------------------------------------------- MQTT


class FakeInfo:
    def __init__(self, published: bool = True) -> None:
        self.published = published

    def is_published(self) -> bool:
        return self.published


class FakeClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, Any, int, bool]] = []
        self.subscribed: list[str] = []
        self.started = False

    def publish(
        self, topic: str, payload: Any, qos: int = 0, retain: bool = False
    ) -> FakeInfo:
        self.published.append((topic, payload, qos, retain))
        return FakeInfo()

    def subscribe(self, topic: str, qos: int = 0) -> None:
        self.subscribed.append(topic)

    def connect_async(self, *_: Any, **__: Any) -> None:
        pass

    def loop_start(self) -> None:
        self.started = True

    def loop_stop(self) -> None:
        pass

    def disconnect(self) -> None:
        pass


class FakeMessage:
    def __init__(self, topic: str, payload: bytes) -> None:
        self.topic, self.payload = topic, payload


class TestMqttPublisher:
    def make(
        self, outbox: Optional[SqliteOutbox] = None
    ) -> tuple[MqttPublisher, FakeClient]:
        requests: list[dict[str, Any]] = []
        publisher = MqttPublisher(
            "127.0.0.1",
            1883,
            "parking-nord",
            "cam-01",
            "edge-1",
            outbox_storage=outbox,
            on_clip_request_cb=requests.append,
        )
        client = FakeClient()
        publisher.client = client  # type: ignore[assignment]
        publisher.requests = requests  # type: ignore[attr-defined]
        return publisher, client

    def test_offline_candidates_go_to_the_outbox(self, tmp_path: Path) -> None:
        outbox = SqliteOutbox(str(tmp_path / "o.db"))
        publisher, client = self.make(outbox)

        publisher.publish_tracks("cam-01", T0, [person()])
        publisher.publish_candidate({"type": "fast_arms"})

        assert client.published == []
        assert outbox.count_pending() == 1

    def test_online_publishes_status_tracks_and_candidates(self) -> None:
        publisher, client = self.make()
        publisher.connect()
        publisher._on_connect(client, None, None, 0)

        publisher.set_fps_estimate(4.26)
        publisher.publish_tracks("cam-01", T0, [person(7)], lost_ids_hint=[3])
        publisher.publish_candidate({"type": "fast_arms"})

        topics = [p[0] for p in client.published]
        assert topics == [
            "surveillance/parking-nord/edge-1/status",
            "surveillance/parking-nord/cam-01/tracks",
            "surveillance/parking-nord/cam-01/candidates",
        ]
        tracks = json.loads(client.published[1][1])
        assert tracks["tracks"][0]["track_id"] == 7 and tracks["lost_ids_hint"] == [3]
        assert publisher.is_connected and publisher.wait_until_connected(0)
        assert client.subscribed == ["surveillance/parking-nord/cam-01/clip-request"]

    def test_clip_requests_and_disconnect(self) -> None:
        publisher, client = self.make()
        publisher._on_connect(client, None, None, 0)

        publisher._on_message(
            client,
            None,
            FakeMessage(publisher.clip_request_topic, b'{"request_id": "r1"}'),
        )
        publisher._on_message(
            client, None, FakeMessage(publisher.clip_request_topic, b"{bad")
        )
        publisher._on_disconnect(client, None, None, 7)
        publisher.disconnect()

        assert publisher.requests == [{"request_id": "r1"}]  # type: ignore[attr-defined]
        assert not publisher.is_connected
        assert json.loads(client.published[-1][1])["state"] == "offline"


# --------------------------------------------------------------------------- affichage


class TestDisplay:
    def frame(self) -> Frame:
        return Frame(image=np.zeros((120, 160, 3), dtype=np.uint8), timestamp=T0)

    def test_annotate_draws_zones_boxes_and_title(self) -> None:
        image = self.frame().image

        out = annotate(
            image, [person()], "cam-01", 4.0, zones=[[(0, 60), (80, 60), (80, 120)]]
        )

        assert out.shape == image.shape and out.any()
        assert not image.any()  # l'image d'origine n'est pas modifiée

    def test_zone_files(self, tmp_path: Path) -> None:
        good = tmp_path / "cam.zones.yaml"
        good.write_text(
            "zones:\n  - name: a\n    kind: restricted\n    polygon: [[0, 0], [5, 0], [5, 5]]\n"
            "  - name: b\n    kind: parking_spots\n    polygon: [[1, 1], [2, 1], [2, 2]]\n",
            encoding="utf-8",
        )
        bad = tmp_path / "bad.zones.yaml"
        bad.write_text("zones:\n  - name: a\n    kind: restricted\n", encoding="utf-8")

        assert load_restricted_polygons(str(good)) == [[(0, 0), (5, 0), (5, 5)]]
        assert load_restricted_polygons(str(bad)) == []
        assert load_restricted_polygons(None) == []

    def test_window_quits_on_q_and_survives_without_gui(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(cv2, "imshow", lambda *_: None)
        monkeypatch.setattr(cv2, "waitKey", lambda *_: ord("q"))
        monkeypatch.setattr(cv2, "destroyWindow", lambda *_: None)
        window = OpenCVDisplay("cam-01")
        assert window.show(self.frame(), [person()], 4.0) is False
        window.close()

        def no_gui(*_: Any) -> None:
            raise cv2.error("The function is not implemented")

        monkeypatch.setattr(cv2, "imshow", no_gui)
        headless = OpenCVDisplay("cam-02")
        assert headless.show(self.frame(), [], 4.0) is True
        assert headless.enabled is False
        assert headless.show(self.frame(), [], 4.0) is True
        headless.close()

    def test_multi_display_stops_if_one_asks(self) -> None:
        class Display:
            def __init__(self, keep: bool) -> None:
                self.keep, self.closed = keep, False

            def show(self, *_: Any) -> bool:
                return self.keep

            def close(self) -> None:
                self.closed = True

        a, b = Display(True), Display(False)
        multi = MultiDisplay([a, b])

        assert multi.show(self.frame(), [], 1.0) is False
        multi.close()
        assert a.closed and b.closed
        assert opencv_display.QUIT_KEYS
