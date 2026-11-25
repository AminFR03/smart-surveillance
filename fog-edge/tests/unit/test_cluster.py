"""Heartbeats, table des pairs et règle commune de reprise de caméra."""

from typing import Optional

import pytest

from fog_edge.domain.cluster import (
    PEER_TIMEOUT_S,
    NodeHeartbeat,
    PeerTable,
    desired_cameras,
)

PRIMARY_OF = {"cam-01": "edge-1", "cam-02": "edge-2", "cam-03": "edge-3"}
ALL = frozenset(PRIMARY_OF)


def hb(
    node: str, running: tuple[str, ...] = (), capable: Optional[frozenset[str]] = None
) -> NodeHeartbeat:
    return NodeHeartbeat(node, True, running, tuple(sorted(capable or ALL)))


def want(
    me: str, running: set[str], *peers: NodeHeartbeat, capable: frozenset[str] = ALL
) -> set[str]:
    return desired_cameras(
        me, capable, frozenset(running), PRIMARY_OF, {p.node_id: p for p in peers}
    )


class TestHeartbeat:
    def test_round_trip(self) -> None:
        beat = NodeHeartbeat("edge-2", True, ("cam-02",), ("cam-01", "cam-02"), 37.5)

        again = NodeHeartbeat.from_payload(beat.to_payload())

        assert (again.node_id, again.running, again.capable, again.cpu_percent) == (
            "edge-2",
            ("cam-02",),
            ("cam-01", "cam-02"),
            37.5,
        )
        assert again.online is True

    def test_last_will_payload_is_offline(self) -> None:
        payload = NodeHeartbeat("edge-2", online=False).to_payload()

        assert NodeHeartbeat.from_payload(payload).online is False


class TestPeerTable:
    def test_a_silent_node_is_dead_after_the_timeout(self) -> None:
        table = PeerTable()
        table.update(hb("edge-2"), now=0.0)

        assert "edge-2" in table.alive(now=PEER_TIMEOUT_S)
        assert "edge-2" not in table.alive(now=PEER_TIMEOUT_S + 0.1)

    def test_an_offline_heartbeat_is_dead_at_once(self) -> None:
        table = PeerTable()
        table.update(NodeHeartbeat("edge-2", online=False), now=0.0)

        assert table.alive(now=0.0) == {}


class TestTakeover:
    def test_every_node_runs_its_own_camera_when_all_are_alive(self) -> None:
        peers = (hb("edge-2", ("cam-02",)), hb("edge-3", ("cam-03",)))

        assert want("edge-1", {"cam-01"}, *peers) == {"cam-01"}

    def test_the_least_loaded_backup_takes_over_a_dead_node(self) -> None:
        # edge-2 est mort ; edge-1 et edge-3 font tourner 1 caméra chacun : égalité -> edge-1
        assert want("edge-1", {"cam-01"}, hb("edge-3", ("cam-03",))) == {
            "cam-01",
            "cam-02",
        }
        assert want("edge-3", {"cam-03"}, hb("edge-1", ("cam-01",))) == {"cam-03"}

    def test_both_backups_agree_on_the_same_owner(self) -> None:
        edge1 = want("edge-1", {"cam-01"}, hb("edge-3", ("cam-03",)))
        edge3 = want("edge-3", {"cam-03"}, hb("edge-1", ("cam-01",)))

        owners = [n for n, w in (("edge-1", edge1), ("edge-3", edge3)) if "cam-02" in w]
        assert owners == ["edge-1"]

    def test_a_less_loaded_node_wins_over_a_smaller_id(self) -> None:
        busy = hb("edge-1", ("cam-01", "cam-03"))

        assert "cam-02" in want("edge-3", set(), busy)
        assert "cam-02" not in want("edge-1", {"cam-01", "cam-03"}, hb("edge-3"))

    def test_only_a_node_with_the_video_can_take_over(self) -> None:
        cannot = frozenset({"cam-01"})

        result = want("edge-1", {"cam-01"}, hb("edge-3", ("cam-03",)), capable=cannot)

        assert result == {"cam-01"}

    def test_a_camera_already_taken_over_is_not_started_twice(self) -> None:
        taken = hb("edge-3", ("cam-03", "cam-02"))

        assert want("edge-1", {"cam-01"}, taken) == {"cam-01"}

    def test_the_backup_gives_the_camera_back_when_the_primary_returns(self) -> None:
        back = hb("edge-2", ())

        assert want(
            "edge-1", {"cam-01", "cam-02"}, back, hb("edge-3", ("cam-03",))
        ) == {"cam-01"}

    def test_the_primary_waits_until_the_backup_has_released_it(self) -> None:
        still_running = hb("edge-1", ("cam-01", "cam-02"))

        assert want("edge-2", set(), still_running, hb("edge-3")) == set()
        assert want("edge-2", set(), hb("edge-1", ("cam-01",)), hb("edge-3")) == {
            "cam-02"
        }

    @pytest.mark.parametrize(
        "me,other,keeps", [("edge-1", "edge-3", True), ("edge-3", "edge-1", False)]
    )
    def test_a_duplicate_is_resolved_by_the_smaller_id(
        self, me: str, other: str, keeps: bool
    ) -> None:
        # edge-2 mort, et les deux secours ont lancé cam-02 en même temps
        mine = {"cam-02", "cam-01" if me == "edge-1" else "cam-03"}
        theirs = ("cam-02", "cam-01" if other == "edge-1" else "cam-03")

        assert ("cam-02" in want(me, mine, hb(other, theirs))) is keeps


def test_a_node_never_seen_is_not_started_yet_so_its_camera_is_not_taken() -> None:
    peers = {"edge-3": hb("edge-3", ("cam-03",))}

    never_seen = desired_cameras(
        "edge-1", ALL, frozenset({"cam-01"}), PRIMARY_OF, peers, known=["edge-3"]
    )
    seen_then_lost = desired_cameras(
        "edge-1",
        ALL,
        frozenset({"cam-01"}),
        PRIMARY_OF,
        peers,
        known=["edge-2", "edge-3"],
    )

    assert never_seen == {"cam-01"}
    assert seen_then_lost == {"cam-01", "cam-02"}
