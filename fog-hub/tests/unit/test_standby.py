"""Fog-hub de secours : élection du hub actif, réserve, reprise, contrat du heartbeat."""

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from jsonschema import Draft7Validator

from fog_hub.adapters.mqtt_hub_link import MqttHubLink, hub_heartbeat_topic
from fog_hub.application.standby_gate import StandbyGate
from fog_hub.domain.standby import HubHeartbeat, should_be_active
from fog_hub.domain.track_state import Detection

CONTRACT = (
    Path(__file__).resolve().parents[3] / "contracts" / "hub-heartbeat.schema.json"
)
T0 = datetime(2026, 11, 20, 14, 0, tzinfo=timezone.utc)


def hub(
    name: str, priority: int, active: bool = False, online: bool = True
) -> HubHeartbeat:
    return HubHeartbeat(name, priority, active, online)


def fight(camera: str = "cam-01") -> Detection:
    return Detection(camera, "violence", ("fight",), (1, 2), None, T0)


class TestElection:
    def test_the_lowest_priority_alive_hub_is_active(self) -> None:
        assert should_be_active("hub-1", 1, {"hub-2": hub("hub-2", 2)})
        assert not should_be_active("hub-2", 2, {"hub-1": hub("hub-1", 1)})

    def test_alone_or_with_dead_peers_i_am_active(self) -> None:
        assert should_be_active("hub-2", 2, {})
        assert should_be_active("hub-2", 2, {"hub-1": hub("hub-1", 1, online=False)})

    def test_same_priority_the_smaller_name_wins(self) -> None:
        assert should_be_active("hub-a", 1, {"hub-b": hub("hub-b", 1)})
        assert not should_be_active("hub-b", 1, {"hub-a": hub("hub-a", 1)})

    def test_heartbeat_round_trip_and_contract(self) -> None:
        schema = Draft7Validator(json.loads(CONTRACT.read_text(encoding="utf-8")))
        beat = hub("hub-2", 2, active=True)

        schema.validate(beat.to_payload())
        schema.validate(HubHeartbeat("hub-2", 2, online=False).to_payload())
        assert HubHeartbeat.from_payload(beat.to_payload()) == HubHeartbeat(
            "hub-2", 2, True, True, beat.to_payload()["sent_at"]
        )


class TestGate:
    def test_alone_the_hub_becomes_active_after_the_grace_and_sends(self) -> None:
        gate = StandbyGate("hub-1", 1, grace_s=4)
        gate.tick(0.0)
        assert gate.offer(fight(), 1.0) is False  # pendant le démarrage : en réserve

        replay = gate.tick(4.0)

        assert gate.active and len(replay) == 1  # rien de perdu au démarrage
        assert gate.offer(fight(), 5.0) is True

    def test_standby_keeps_quiet_while_the_primary_is_alive(self) -> None:
        gate = StandbyGate("hub-2", 2, grace_s=4)
        gate.on_peer(hub("hub-1", 1, active=True), 0.0)
        gate.tick(0.0)
        gate.on_peer(hub("hub-1", 1, active=True), 4.0)

        assert gate.tick(5.0) == []
        assert gate.offer(fight(), 5.5) is False
        assert not gate.active

    def test_takeover_replays_only_what_happened_after_the_primary_died(self) -> None:
        gate = StandbyGate("hub-2", 2, grace_s=4, timeout_s=10)
        gate.tick(0.0)
        gate.on_peer(hub("hub-1", 1, active=True), 3.0)
        gate.tick(5.0)
        gate.offer(fight("cam-01"), 2.0)  # avant le dernier signe de vie : déjà traité
        gate.offer(fight("cam-02"), 8.0)  # pendant la panne
        gate.offer(fight("cam-03"), 12.0)

        replay = gate.tick(14.0)  # 11 s sans heartbeat de hub-1

        assert gate.active
        assert [d.camera_id for d in replay] == ["cam-02", "cam-03"]
        assert gate.heartbeat().active is True

    def test_last_will_triggers_the_takeover_at_once(self) -> None:
        gate = StandbyGate("hub-2", 2, grace_s=0)
        gate.on_peer(hub("hub-1", 1, active=True), 0.0)
        gate.tick(0.0)

        gate.on_peer(hub("hub-1", 1, online=False), 1.0)

        gate.tick(1.0)
        assert gate.active

    def test_the_backup_steps_back_when_the_primary_returns(self) -> None:
        gate = StandbyGate("hub-2", 2, grace_s=0)
        gate.tick(0.0)
        assert gate.active

        gate.on_peer(hub("hub-1", 1), 10.0)
        gate.tick(10.0)

        assert not gate.active
        assert gate.offer(fight(), 11.0) is False

    def test_returning_primary_does_not_replay_what_the_backup_sent(self) -> None:
        gate = StandbyGate("hub-1", 1, grace_s=4)
        gate.tick(0.0)
        gate.on_peer(hub("hub-2", 2, active=True), 1.0)  # le secours travaille encore
        gate.offer(fight(), 0.5)  # rattrapage de la session persistante

        assert gate.tick(4.0) == []
        assert gate.active

    def test_old_reserve_is_dropped_and_own_heartbeat_ignored(self) -> None:
        gate = StandbyGate("hub-2", 2, grace_s=0, keep_s=5)
        gate.on_peer(hub("hub-2", 2, active=True), 0.0)
        gate.on_peer(hub("hub-1", 1, active=True), 0.0)
        gate.tick(0.0)
        gate.offer(fight("cam-01"), 0.0)
        gate.offer(fight("cam-02"), 9.0)  # cam-01 a plus de 5 s : oubliée

        assert gate.alive_peers(9.0).keys() == {"hub-1"}
        assert [d.camera_id for d in gate.tick(11.0)] == ["cam-02"]
        assert gate.heartbeat(online=False).active is False


class FakeClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, dict[str, Any], bool]] = []
        self.subscribed: list[str] = []

    def publish(
        self, topic: str, payload: str, qos: int = 0, retain: bool = False
    ) -> Any:
        self.published.append((topic, json.loads(payload), retain))

        class Info:
            def wait_for_publish(self, timeout: float = 0) -> None:
                pass

        return Info()

    def subscribe(self, topic: str, qos: int = 0) -> None:
        self.subscribed.append(topic)

    def connect_async(self, *_: Any, **__: Any) -> None:
        pass

    def loop_start(self) -> None:
        pass

    def loop_stop(self) -> None:
        pass

    def disconnect(self) -> None:
        pass

    def is_connected(self) -> bool:
        return True


class Message:
    def __init__(self, payload: bytes) -> None:
        self.payload = payload


def test_hub_link_publishes_and_listens() -> None:
    received: list[Any] = []
    link = MqttHubLink("127.0.0.1", 1883, "parking-nord", "hub-2", received.append)
    client = FakeClient()
    link.client = client  # type: ignore[assignment]

    link.connect()
    link._on_connect(client, None, None, 0)
    link.publish(hub("hub-2", 2, active=True))
    link._on_message(client, None, Message(b'{"hub_node": "hub-1", "priority": 1}'))
    link._on_message(client, None, Message(b"oops"))
    link.close(hub("hub-2", 2, online=False))

    assert client.subscribed == ["surveillance/parking-nord/+/hub-heartbeat"]
    assert client.published[0][0] == hub_heartbeat_topic("parking-nord", "hub-2")
    assert client.published[-1][1]["online"] is False and client.published[-1][2]
    assert received == [{"hub_node": "hub-1", "priority": 1}]


def test_daemon_sends_alerts_only_when_active(tmp_path: Path) -> None:
    from fog_hub.main import HubDaemon, parse_args

    daemon = HubDaemon(
        parse_args(
            [
                "--hub-node",
                "hub-2",
                "--priority",
                "2",
                "--outbox",
                str(tmp_path / "o.db"),
            ]
        )
    )
    sent: list[Detection] = []
    daemon.dispatcher.handle = sent.append  # type: ignore[method-assign,assignment]
    daemon.handle_hub_heartbeat(hub("hub-1", 1, active=True).to_payload())
    daemon.handle_hub_heartbeat({"bad": "payload"})

    daemon._process(lambda: [fight()])

    assert sent == []  # secours : en réserve
    assert "hub-1" in daemon.gate.alive_peers(time.monotonic())
    daemon.outbox.close()
