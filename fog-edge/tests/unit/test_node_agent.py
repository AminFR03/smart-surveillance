"""Agent de nœud : démarrage, reprise d'une caméra, rendu au principal, caméra qui plante."""

from typing import Optional

from fog_edge.domain.cluster import NodeHeartbeat
from fog_edge.node import NodeAgent, build_agent, parse_node_args


class FakeRunner:
    def __init__(self) -> None:
        self.alive: set[str] = set()
        self.asked_stop: set[str] = set()
        self.ended: list[tuple[str, Optional[int], bool]] = []
        self.started: list[str] = []

    def start(self, camera_id: str) -> None:
        self.alive.add(camera_id)
        self.started.append(camera_id)

    def stop(self, camera_id: str) -> None:
        self.asked_stop.add(camera_id)

    def running(self) -> frozenset[str]:
        return frozenset(self.alive)

    def stopping(self) -> frozenset[str]:
        return frozenset(self.asked_stop & self.alive)

    def reap(self) -> list[tuple[str, Optional[int], bool]]:
        ended, self.ended = self.ended, []
        return ended

    def stop_all(self) -> None:
        self.alive.clear()

    def finish(self, camera_id: str, code: int) -> None:
        """Le processus de la caméra se termine."""
        self.alive.discard(camera_id)
        self.ended.append((camera_id, code, camera_id in self.asked_stop))
        self.asked_stop.discard(camera_id)


def beat(node: str, *running: str, online: bool = True) -> dict:
    capable = ("cam-01", "cam-02", "cam-03")
    return NodeHeartbeat(node, online, running, capable).to_payload()


def agent(node: str = "edge-1") -> tuple[NodeAgent, FakeRunner]:
    runner = FakeRunner()
    primaries = frozenset({f"cam-0{node[-1]}"})
    backups = frozenset({"cam-01", "cam-02", "cam-03"}) - primaries
    return NodeAgent(node, primaries, backups, runner, grace_s=4.0), runner


def test_waits_for_the_others_before_deciding() -> None:
    node, runner = agent()

    node.tick(0.0)
    assert runner.started == []

    node.tick(4.0)
    assert runner.started == ["cam-01"]


def test_takes_over_the_camera_of_a_dead_node() -> None:
    node, runner = agent("edge-1")
    node.on_heartbeat(beat("edge-2", "cam-02"), 0.0)
    node.on_heartbeat(beat("edge-3", "cam-03"), 0.0)
    node.tick(0.0)
    node.tick(5.0)
    assert runner.running() == {"cam-01"}

    node.on_heartbeat(
        beat("edge-3", "cam-03"), 8.0
    )  # edge-2 ne donne plus de nouvelles
    node.tick(11.0)

    assert runner.running() == {"cam-01", "cam-02"}


def test_last_will_triggers_the_takeover_without_waiting() -> None:
    node, runner = agent("edge-1")
    node.on_heartbeat(beat("edge-2", "cam-02"), 0.0)
    node.on_heartbeat(beat("edge-3", "cam-03"), 0.0)
    node.tick(0.0)
    node.tick(5.0)

    node.on_heartbeat(beat("edge-2", online=False), 6.0)
    node.tick(6.0)

    assert "cam-02" in runner.running()


def test_gives_the_camera_back_when_the_primary_returns() -> None:
    node, runner = agent("edge-1")
    node.on_heartbeat(beat("edge-2", online=False), 0.0)  # edge-2 est tombé
    node.on_heartbeat(beat("edge-3", "cam-03"), 0.0)
    node.tick(0.0)
    node.tick(5.0)
    assert runner.running() == {"cam-01", "cam-02"}

    node.on_heartbeat(beat("edge-2"), 6.0)  # edge-2 redémarre
    node.on_heartbeat(beat("edge-3", "cam-03"), 6.0)
    node.tick(6.0)

    assert runner.asked_stop == {"cam-02"}


def test_a_crashing_camera_is_retried_later_not_in_a_loop() -> None:
    node, runner = agent("edge-1")
    node.tick(0.0)
    node.tick(5.0)
    runner.finish("cam-01", code=2)

    node.tick(6.0)
    assert runner.started.count("cam-01") == 1

    node.tick(6.0 + node.retry_after_s)
    assert runner.started.count("cam-01") == 2


def test_its_own_heartbeat_is_ignored() -> None:
    node, _ = agent("edge-1")

    node.on_heartbeat(beat("edge-1", "cam-01"), 0.0)

    assert node.peers.known() == []


def test_heartbeat_lists_what_runs_and_what_it_can_run() -> None:
    node, _ = agent("edge-2")
    node.tick(0.0)
    node.tick(5.0)

    payload = node.heartbeat().to_payload()

    assert payload["running"] == ["cam-02"]
    assert payload["capable"] == ["cam-01", "cam-02", "cam-03"]
    assert node.heartbeat(online=False).running == ()


def test_backups_without_their_video_are_dropped(tmp_path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "cam01.mp4").write_bytes(b"x")
    args = parse_node_args(
        [
            "--node",
            "edge-2",
            "--backup",
            "cam-01",
            "cam-03",
            "--videos-dir",
            str(tmp_path),
        ]
    )

    node, options = build_agent(args)

    assert node.primaries == {"cam-02"}
    assert node.backups == {"cam-01"}
    assert options.node_id == "edge-2"
