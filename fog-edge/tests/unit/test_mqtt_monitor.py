"""Le moniteur MQTT de la démo résume correctement le trafic des caméras."""

import json
import re

from fog_edge.mqtt_monitor import MonitorState

ANSI = re.compile(r"\x1b\[[0-9;]*m")


def tracks(camera_id: str, *items: tuple[int, str]) -> bytes:
    return json.dumps(
        {
            "schema_version": 1,
            "camera_id": camera_id,
            "frame_ts": "2026-11-20T22:14:03.200Z",
            "tracks": [
                {"track_id": i, "label": label, "bbox": [0, 0, 1, 1], "confidence": 0.9}
                for i, label in items
            ],
        }
    ).encode()


def screen(state: MonitorState, now: float) -> str:
    return ANSI.sub("", state.render("127.0.0.1:1883", "parking-nord", now=now))


def test_counts_people_vehicles_and_message_rate_per_camera() -> None:
    state = MonitorState()
    for i in range(15):  # 15 messages en 3 s = 5 par seconde
        state.on_message(
            "surveillance/parking-nord/cam-01/tracks",
            tracks("cam-01", (12, "person"), (3, "car")),
            now=i * 0.2,
        )

    line = next(
        row for row in screen(state, now=3.0).splitlines() if row.startswith("cam-01")
    )

    assert "online" in line
    assert "5.0" in line
    assert "#12 #3(car)" in line
    assert re.search(r"\s1\s+1\s", line)


def test_status_messages_mark_a_camera_offline() -> None:
    state = MonitorState()
    state.on_message("surveillance/parking-nord/cam-02/tracks", tracks("cam-02"), now=0)

    state.on_message(
        "surveillance/parking-nord/edge-2/status",
        json.dumps({"state": "offline", "camera_id": "cam-02"}).encode(),
        now=1,
    )

    assert "offline" in next(
        row for row in screen(state, 1).splitlines() if row.startswith("cam-02")
    )


def test_a_silent_camera_is_flagged() -> None:
    state = MonitorState()
    state.on_message("surveillance/parking-nord/cam-03/tracks", tracks("cam-03"), now=0)

    assert "silence" in next(
        row for row in screen(state, 10).splitlines() if row.startswith("cam-03")
    )


def test_candidates_are_listed_newest_first() -> None:
    state = MonitorState()
    for kind, speed in (("close_contact", 0.1), ("fast_arms", 5.7)):
        state.on_message(
            "surveillance/parking-nord/cam-02/candidates",
            json.dumps(
                {
                    "camera_id": "cam-02",
                    "type": kind,
                    "features": {"wrist_speed_max": speed},
                }
            ).encode(),
        )

    text = screen(state, 0)

    assert text.index("fast_arms") < text.index("close_contact")
    assert "vitesse poignets 5.7" in text


def test_ignores_garbage_and_foreign_topics() -> None:
    state = MonitorState()

    state.on_message("surveillance/parking-nord/cam-01/tracks", b"\xff not json", now=0)
    state.on_message("other/topic", b"{}", now=0)

    assert "en attente des caméras" in screen(state, 0)


def heartbeat(node: str, *running: str, online: bool = True) -> bytes:
    return json.dumps(
        {
            "node_id": node,
            "online": online,
            "running": list(running),
            "cpu_percent": 42.0,
        }
    ).encode()


def test_nodes_and_the_camera_taken_over_are_shown() -> None:
    state = MonitorState()
    state.on_message("surveillance/parking-nord/cam-02/tracks", tracks("cam-02"), now=0)
    state.on_message(
        "surveillance/parking-nord/edge-2/heartbeat",
        heartbeat("edge-2", online=False),
        now=0,
    )
    state.on_message(
        "surveillance/parking-nord/edge-3/heartbeat",
        heartbeat("edge-3", "cam-03", "cam-02"),
        now=0,
    )

    text = screen(state, 1)

    cam02 = next(row for row in text.splitlines() if row.startswith("cam-02"))
    assert "edge-3 (reprise)" in cam02
    assert re.search(r"edge-2\s+○ hors ligne", text)
    assert re.search(
        r"edge-3\s+● en ligne\s+CPU\s+42 %\s+caméras : cam-03, cam-02", text
    )


def test_a_silent_node_turns_offline_after_10_seconds() -> None:
    state = MonitorState()
    state.on_message(
        "surveillance/parking-nord/edge-1/heartbeat",
        heartbeat("edge-1", "cam-01"),
        now=0,
    )

    assert "en ligne" in screen(state, 10)
    assert "hors ligne" in screen(state, 10.5)


def test_tracks_after_an_offline_status_mean_the_camera_runs_again() -> None:
    state = MonitorState()
    state.on_message(
        "surveillance/parking-nord/edge-2/status",
        json.dumps({"state": "offline", "camera_id": "cam-02"}).encode(),
        now=0,
    )

    state.on_message("surveillance/parking-nord/cam-02/tracks", tracks("cam-02"), now=1)

    assert "online" in next(
        row for row in screen(state, 1).splitlines() if row.startswith("cam-02")
    )


def test_hubs_active_and_backup_are_shown() -> None:
    state = MonitorState()
    for hub, priority, active in (("hub-1", 1, False), ("hub-2", 2, True)):
        state.on_message(
            f"surveillance/parking-nord/{hub}/hub-heartbeat",
            json.dumps(
                {
                    "hub_node": hub,
                    "priority": priority,
                    "active": active,
                    "online": hub == "hub-2",
                }
            ).encode(),
            now=0,
        )

    text = screen(state, 1)

    assert re.search(r"hub-1\s+○ hors ligne\s+priorité 1", text)
    assert re.search(r"hub-2\s+● ACTIF\s+priorité 2", text)
