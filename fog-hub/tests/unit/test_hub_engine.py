"""Du message MQTT des caméras jusqu'à l'alerte v2 (moteur + répartiteur), sans réseau."""

import base64
import json
from datetime import datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Sequence

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from fog_hub.application.evaluate_tracks import HubEngine
from fog_hub.application.raise_alert import (
    PLACEHOLDER_JPEG,
    AlertDispatcher,
    NightHours,
)
from fog_hub.domain.track_state import Detection
from fog_hub.domain.zones import Zone

CONTRACT = Path(__file__).resolve().parents[3] / "contracts" / "alert-event.schema.json"
VALIDATOR = Draft202012Validator(
    json.loads(CONTRACT.read_text(encoding="utf-8")), format_checker=FormatChecker()
)
T0 = datetime(2026, 11, 20, 14, 0, 0, tzinfo=timezone.utc)
NEVER_NIGHT = NightHours(time(0, 0), time(0, 0))
ALWAYS_NIGHT = NightHours(time(0, 0), time(23, 59))
JPEG = base64.b64encode(b"\xff\xd8\xff\xe0" + b"\x00" * 40).decode()


class FakePublisher:
    def __init__(self, connected: bool = True) -> None:
        self.connected = connected
        self.sent: list[dict[str, Any]] = []

    def is_connected(self) -> bool:
        return self.connected

    def publish_alert(self, alert: dict[str, Any]) -> None:
        self.sent.append(alert)


class FakeOutbox:
    def __init__(self) -> None:
        self.saved: list[dict[str, Any]] = []

    def save(self, topic: str, payload: dict[str, Any], qos: int = 1) -> int:
        self.saved.append(payload)
        return len(self.saved)

    def get_pending(self, limit: int = 100) -> list[Any]:
        return []

    def mark_sent(self, message_id: int) -> None:
        pass

    def count_pending(self) -> int:
        return len(self.saved)


class FakeSnapshots:
    def __init__(self, frames: Sequence[str] = (JPEG,)) -> None:
        self.frames = list(frames)
        self.asked: list[list[str]] = []

    def keyframes(self, camera_ids: Sequence[str]) -> list[str]:
        self.asked.append(list(camera_ids))
        return list(self.frames)


def dispatcher(**overrides: Any) -> AlertDispatcher:
    options: dict[str, Any] = {
        "site": "parking-nord",
        "hub_node": "hub-1",
        "publisher": FakePublisher(),
        "outbox": FakeOutbox(),
        "keyframes": FakeSnapshots(),
        "night": NEVER_NIGHT,
    }
    return AlertDispatcher(**(options | overrides))


def detection(camera: str = "cam-01", t: float = 0.0, **overrides: Any) -> Detection:
    values: dict[str, Any] = {
        "camera_id": camera,
        "event_type": "violence",
        "reasons": ("fight",),
        "track_ids": (3, 4),
        "zone": None,
        "detected_at": T0 + timedelta(seconds=t),
    }
    return Detection(**(values | overrides))


def intrusion(camera: str, t: float, zone: str) -> Detection:
    return detection(
        camera, t, event_type="intrusion", reasons=("restricted_zone",), zone=zone
    )


def tracks_message(
    camera: str, t: float, *tracks: tuple[int, str, list[float]]
) -> dict[str, Any]:
    stamp = (T0 + timedelta(seconds=t)).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    return {
        "schema_version": 1,
        "camera_id": camera,
        "frame_ts": stamp,
        "tracks": [
            {"track_id": i, "label": label, "bbox": bbox, "confidence": 0.9}
            for i, label, bbox in tracks
        ],
    }


class TestDispatcher:
    def test_a_fight_seen_by_one_camera_is_suspect(self) -> None:
        alert = dispatcher().handle(detection())

        assert alert is not None
        assert (alert["severity"], alert["score"]) == ("suspect", 50)
        assert alert["reasons"] == ["fight"]
        VALIDATOR.validate(alert)

    def test_a_second_camera_confirming_makes_it_critical(self) -> None:
        d = dispatcher()
        d.handle(detection("cam-01", 0))

        alert = d.handle(detection("cam-02", 4))

        assert alert is not None
        assert alert["severity"] == "critical"
        assert alert["cameras"] == ["cam-01", "cam-02"]
        assert "multi_camera" in alert["reasons"]
        VALIDATOR.validate(alert)

    def test_one_incident_seen_by_two_cameras_gives_one_critical_alert(self) -> None:
        d = dispatcher()
        d.handle(detection("cam-01", 0))
        critical = d.handle(detection("cam-02", 1))

        again_cam01 = d.handle(detection("cam-01", 2))
        again_cam02 = d.handle(detection("cam-02", 3))

        assert critical is not None and critical["severity"] == "critical"
        assert again_cam01 is None and again_cam02 is None

    def test_cameras_more_than_10_seconds_apart_are_not_merged(self) -> None:
        d = dispatcher()
        d.handle(detection("cam-01", 0))

        alert = d.handle(detection("cam-02", 15))

        assert alert is not None and alert["cameras"] == ["cam-02"]

    def test_intrusions_in_two_different_zones_are_two_alerts(self) -> None:
        # le cas de la capture : une personne dans la zone de cam-01, une autre dans celle de cam-02
        d = dispatcher()
        d.handle(intrusion("cam-01", 0, "zone-interdite-cam-01"))

        alert = d.handle(intrusion("cam-02", 4, "zone-interdite-cam-02"))

        assert alert is not None
        assert alert["cameras"] == ["cam-02"]
        assert "multi_camera" not in alert["reasons"]
        assert (alert["score"], alert["zone"]) == (30, "zone-interdite-cam-02")

    def test_the_same_zone_seen_by_two_cameras_is_one_incident(self) -> None:
        d = dispatcher()
        d.handle(intrusion("cam-01", 0, "entree-parking"))

        alert = d.handle(intrusion("cam-02", 4, "entree-parking"))

        assert alert is not None and alert["cameras"] == ["cam-01", "cam-02"]
        assert "multi_camera" in alert["reasons"]

    def test_loitering_on_two_cameras_is_never_merged(self) -> None:
        d = dispatcher()
        rodeur = {"event_type": "loitering", "reasons": ("loitering_near_car",)}
        d.handle(detection("cam-01", 0, **rodeur))

        alert = d.handle(detection("cam-02", 3, **rodeur))

        assert alert is not None and alert["cameras"] == ["cam-02"]

    def test_the_camera_that_saw_it_gives_the_first_image(self) -> None:
        snapshots = FakeSnapshots()
        d = dispatcher(keyframes=snapshots)
        d.handle(detection("cam-02", 0))

        d.handle(detection("cam-01", 2, reasons=("fight", "person_down")))

        assert snapshots.asked[-1] == ["cam-01", "cam-02"]
        d.handle(detection("cam-03", 3, reasons=("fight", "person_down")))
        assert snapshots.asked[-1][0] == "cam-03"

    def test_the_same_alert_is_not_repeated_during_the_cooldown(self) -> None:
        d = dispatcher(cooldown_s=30)

        assert d.handle(detection(t=0)) is not None
        assert d.handle(detection(t=10)) is None
        assert d.handle(detection(t=31)) is not None

    def test_a_worse_situation_breaks_the_cooldown_with_a_new_event_id(self) -> None:
        d = dispatcher()
        first = d.handle(detection("cam-01", 0))

        worse = d.handle(detection("cam-01", 5, reasons=("fight", "person_down")))

        assert first is not None and worse is not None
        assert worse["severity"] == "critical"
        assert worse["event_id"] != first["event_id"]

    def test_night_is_only_a_bonus(self) -> None:
        d = dispatcher(night=ALWAYS_NIGHT)

        alert = d.handle(
            detection(reasons=("restricted_zone",), event_type="intrusion")
        )

        assert alert is not None
        assert (alert["score"], alert["severity"]) == (45, "suspect")
        assert d.handle(detection(camera="cam-03", reasons=("night",))) is None

    def test_keyframes_come_from_the_cameras_and_never_miss(self) -> None:
        snapshots = FakeSnapshots(frames=[])
        alert = dispatcher(keyframes=snapshots).handle(detection())

        assert alert is not None
        assert snapshots.asked == [["cam-01"]]
        assert alert["keyframes_jpeg_base64"] == [PLACEHOLDER_JPEG]
        VALIDATOR.validate(alert)

    def test_candidate_keyframes_are_used_first(self) -> None:
        own = base64.b64encode(b"\xff\xd8\xff\xe1" + b"\x01" * 10).decode()

        alert = dispatcher().handle(detection(keyframes_jpeg_base64=(own,)))

        assert alert is not None and alert["keyframes_jpeg_base64"][0] == own

    def test_alerts_wait_in_the_outbox_when_the_cloud_is_down(self) -> None:
        outbox = FakeOutbox()
        publisher = FakePublisher(connected=False)

        dispatcher(publisher=publisher, outbox=outbox).handle(detection())

        assert publisher.sent == []
        assert len(outbox.saved) == 1

    def test_critical_alerts_ring_the_siren(self) -> None:
        class Siren:
            rang: list[str] = []

            def activate(self, reason: str, severity: str) -> None:
                self.rang.append(severity)

            def deactivate(self) -> None:
                pass

        siren = Siren()
        d = dispatcher(siren=siren)
        d.handle(detection("cam-01", 0))
        d.handle(detection("cam-02", 1))

        assert siren.rang == ["critical"]


class TestEngine:
    def test_people_talking_never_produce_an_alert(self) -> None:
        engine = HubEngine(zones={"cam-01": []})
        detections = []
        for i in range(100):  # 20 s à 5 i/s : 2 personnes proches qui discutent
            detections += engine.on_tracks(
                tracks_message(
                    "cam-01",
                    i * 0.2,
                    (1, "person", [100, 50, 140, 200]),
                    (2, "person", [150, 50, 190, 200]),
                )
            )
        detections += engine.on_candidate(
            {
                "camera_id": "cam-01",
                "type": "fast_arms",
                "track_ids": [1, 2],
                "frame_ts": "2026-11-20T14:00:20Z",
                "features": {"wrist_speed_max": 3.41},
            }
        )

        assert detections == []

    def test_feet_in_the_restricted_zone_give_an_intrusion(self) -> None:
        zone = Zone(
            "zone-interdite-cam-02",
            "restricted",
            ((0, 195), (360, 195), (360, 288), (0, 288)),
        )
        engine = HubEngine(zones={"cam-02": [zone]})

        found = [
            d
            for i in range(15)
            for d in engine.on_tracks(
                tracks_message("cam-02", i * 0.2, (9, "person", [100, 120, 140, 240]))
            )
        ]

        assert found
        assert found[0].event_type == "intrusion"
        assert found[0].zone == "zone-interdite-cam-02"
        assert found[0].track_ids == (9,)

    def test_a_fast_arms_candidate_becomes_a_contract_compliant_alert(self) -> None:
        engine = HubEngine()
        found = engine.on_candidate(
            {
                "camera_id": "cam-02",
                "type": "fast_arms",
                "track_ids": [5, 6],
                "frame_ts": "2026-11-20T14:00:20.400Z",
                "window_s": 3.0,
                "features": {"wrist_speed_max": 6.65},
                "keyframes_jpeg_base64": [JPEG],
            }
        )

        alert = dispatcher().handle(found[0])

        assert alert is not None
        assert alert["event_type"] == "violence"
        assert alert["detected_at"] == "2026-11-20T14:00:20Z"
        assert alert["track_ids"] == [5, 6]
        VALIDATOR.validate(alert)

    def test_old_tracks_are_forgotten(self) -> None:
        engine = HubEngine()
        engine.on_tracks(tracks_message("cam-01", 0, (1, "person", [0, 0, 10, 10])))
        engine.on_tracks(tracks_message("cam-01", 40, (2, "person", [0, 0, 10, 10])))

        assert ("cam-01", 1) not in engine._last_seen


@pytest.mark.parametrize("hours,expected", [("21-6", True), ("none", False)])
def test_night_hours_parsing(hours: str, expected: bool) -> None:
    from fog_hub.main import parse_night

    late = datetime(2026, 11, 20, 23, 30).astimezone()

    assert parse_night(hours).contains(late) is expected
