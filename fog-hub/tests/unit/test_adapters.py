"""Adaptateurs du hub sans réseau externe : outbox SQLite, clips, config, sirène, images clés."""

import base64
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Iterator

import pytest

from fog_hub.adapters.clip_store import LocalClipStore
from fog_hub.adapters.http_snapshots import HttpSnapshotSource, parse_snapshot_urls
from fog_hub.adapters.siren import ConsoleSiren
from fog_hub.adapters.sqlite_outbox import SQLiteOutbox
from fog_hub.application.build_clip import request_clip_from_edge
from fog_hub.config import HubConfig
from fog_hub.domain.correlation import MultiCameraCorrelator
from fog_hub.domain.rules.vehicle_theft import evaluate_vehicle_theft
from fog_hub.domain.track_state import TrackHistory

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


class TestSQLiteOutbox:
    def test_messages_come_back_in_order_and_are_removed_once_sent(
        self, tmp_path: Path
    ) -> None:
        outbox = SQLiteOutbox(str(tmp_path / "sub" / "outbox.db"))
        first = outbox.save("t/a", {"n": 1})
        outbox.save("t/b", {"n": 2}, qos=0)

        pending = outbox.get_pending()

        assert [m.payload["n"] for m in pending] == [1, 2]
        assert pending[1].qos == 0
        outbox.mark_sent(first)
        assert outbox.count_pending() == 1
        outbox.close()

    def test_survives_a_restart(self, tmp_path: Path) -> None:
        path = str(tmp_path / "outbox.db")
        SQLiteOutbox(path).save("t", {"kept": True})

        again = SQLiteOutbox(path)

        assert again.get_pending()[0].payload == {"kept": True}
        again.close()

    def test_in_memory(self) -> None:
        outbox = SQLiteOutbox(":memory:")
        outbox.save("t", {})
        assert outbox.count_pending() == 1


class TestClipStore:
    def test_save_find_delete(self, tmp_path: Path) -> None:
        store = LocalClipStore(str(tmp_path / "clips"))

        path = store.save_clip("evt-1", b"mp4")

        assert Path(path).read_bytes() == b"mp4"
        assert store.get_clip_path("evt-1") == path
        assert store.delete_clip("evt-1") is True
        assert store.get_clip_path("evt-1") is None
        assert store.delete_clip("evt-1") is False


def test_config_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SITE", "parking-sud")
    monkeypatch.setenv("MQTT_HOST", "broker")
    monkeypatch.setenv("COOLDOWN_SECONDS", "12")
    monkeypatch.setenv("LOG_LEVEL", "debug")

    config = HubConfig.from_env()

    assert (config.site, config.local_mqtt_host) == ("parking-sud", "broker")
    assert config.cooldown_seconds == 12.0
    assert config.log_level == "DEBUG"


def test_console_siren(capsys: pytest.CaptureFixture[str]) -> None:
    siren = ConsoleSiren()

    siren.activate("violence (cam-01)", "critical")
    siren.deactivate()

    assert (
        "*** [ALARME LOCALE] CRITICAL : violence (cam-01) ***"
        in capsys.readouterr().out
    )


class _Snapshot(BaseHTTPRequestHandler):
    def do_GET(self) -> None:  # noqa: N802 (nom imposé par http.server)
        body = {"/ok.jpg": JPEG, "/big.jpg": JPEG + b"x" * 200_000}.get(self.path)
        if body is None:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: Any) -> None:
        pass


@pytest.fixture
def snapshot_server() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _Snapshot)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


class TestHttpSnapshots:
    def test_keeps_only_valid_small_jpegs(self, snapshot_server: str) -> None:
        source = HttpSnapshotSource(
            {
                "cam-01": f"{snapshot_server}/ok.jpg",
                "cam-02": f"{snapshot_server}/big.jpg",
                "cam-03": f"{snapshot_server}/missing.jpg",
            }
        )

        frames = source.keyframes(["cam-01", "cam-02", "cam-03", "cam-09"])

        assert frames == [base64.b64encode(JPEG).decode()]

    def test_parse_urls(self) -> None:
        urls = parse_snapshot_urls(
            " cam-01=http://a/s.jpg , bad, cam-02=http://b/s.jpg"
        )

        assert urls == {"cam-01": "http://a/s.jpg", "cam-02": "http://b/s.jpg"}


class TestPlaceholders:
    def test_correlator_has_no_group_yet(self) -> None:
        now = datetime(2026, 11, 20, tzinfo=timezone.utc)
        correlator = MultiCameraCorrelator()

        assert correlator.update([], now) == []
        correlator._prune_expired(now)

    def test_vehicle_theft_rule_is_not_active_yet(self) -> None:
        assert evaluate_vehicle_theft(TrackHistory(1, "car", "cam-01"), []) == []


def test_clip_request_goes_to_the_edge() -> None:
    class Requester:
        asked: list[dict[str, Any]] = []

        def request_clip(self, **kwargs: Any) -> None:
            self.asked.append(kwargs)

    requester = Requester()
    at = datetime(2026, 11, 20, tzinfo=timezone.utc)

    request_clip_from_edge(requester, "parking-nord", "cam-02", "evt-9", at)

    assert requester.asked == [
        {
            "site": "parking-nord",
            "camera_id": "cam-02",
            "event_id": "evt-9",
            "detected_at": at,
        }
    ]


class TestHubOptions:
    def test_defaults_point_at_the_three_local_cameras(self) -> None:
        from fog_hub.main import parse_args

        args = parse_args([])

        assert args.mqtt_host == "127.0.0.1"
        assert parse_snapshot_urls(args.snapshots)["cam-03"].endswith(
            ":8103/snapshot.jpg"
        )
        assert args.zones_dir is None

    def test_command_line_and_environment(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from fog_hub.main import parse_args

        monkeypatch.setenv("FIGHT_WRIST_SPEED", "5.5")

        args = parse_args(
            ["--zones-dir", "zones", "--cooldown", "10", "--night", "none"]
        )

        assert args.fight_wrist_speed == 5.5
        assert (str(args.zones_dir), args.cooldown, args.night) == (
            "zones",
            10.0,
            "none",
        )
