"""Offloading horizontal de la pose : règle de choix, messages, client caméra, serveur nœud."""

import json
import threading
from datetime import datetime, timezone
from typing import Any, Mapping, Optional, Sequence

import numpy as np

from fog_edge.adapters.pose_offload import (
    MqttOffloadLink,
    OffloadingPoseEstimator,
    PoseOffloadServer,
    answer_pose_request,
    frame_to_jpeg_base64,
    jpeg_base64_to_frame,
)
from fog_edge.domain.cluster import NodeHeartbeat
from fog_edge.domain.detection import BBox, Frame, KeyPoint, Pose, Track
from fog_edge.domain.offload import (
    choose_pose_helper,
    decode_poses,
    decode_tracks,
    encode_pose_request,
    encode_poses,
)

T0 = datetime(2026, 11, 20, 14, 0, tzinfo=timezone.utc)


def worker(
    node: str, cpu: Optional[float], online: bool = True, serves: bool = True
) -> NodeHeartbeat:
    return NodeHeartbeat(node, online, cpu_percent=cpu, pose_worker=serves)


def peers(*beats: NodeHeartbeat) -> dict[str, NodeHeartbeat]:
    return {b.node_id: b for b in beats}


def pose(track_id: int, x: float = 1.0) -> Pose:
    return Pose(tuple(KeyPoint(x + i, 2.0 * i, 0.9) for i in range(17)), track_id)


def person(track_id: int) -> Track:
    return Track(track_id, "person", BBox(x1=10, y1=10, x2=40, y2=90), 0.9)


def frame() -> Frame:
    return Frame(image=np.full((48, 64, 3), 100, dtype=np.uint8), timestamp=T0)


class TestRule:
    def test_no_offloading_below_the_threshold(self) -> None:
        assert choose_pose_helper("edge-1", 70.0, peers(worker("edge-2", 10.0))) is None
        assert choose_pose_helper("edge-1", None, peers(worker("edge-2", 10.0))) is None

    def test_the_least_loaded_helper_wins(self) -> None:
        everyone = peers(worker("edge-2", 40.0), worker("edge-3", 25.0))

        assert choose_pose_helper("edge-1", 95.0, everyone) == "edge-3"

    def test_the_helper_must_be_clearly_less_loaded(self) -> None:
        assert choose_pose_helper("edge-1", 90.0, peers(worker("edge-2", 75.0))) is None
        assert (
            choose_pose_helper("edge-1", 90.0, peers(worker("edge-2", 70.0)))
            == "edge-2"
        )

    def test_only_live_pose_workers_can_help(self) -> None:
        candidates = peers(
            worker("edge-2", 5.0, online=False),
            worker("edge-3", 5.0, serves=False),
            worker("edge-4", None),
            worker("edge-1", 5.0),  # soi-même
        )

        assert choose_pose_helper("edge-1", 99.0, candidates) is None


class TestMessages:
    def test_heartbeat_announces_the_pose_worker(self) -> None:
        beat = NodeHeartbeat("edge-3", cpu_percent=20.0, pose_worker=True)

        assert NodeHeartbeat.from_payload(beat.to_payload()).pose_worker is True
        assert NodeHeartbeat.from_payload({"node_id": "x"}).pose_worker is False

    def test_request_keeps_only_people(self) -> None:
        car = Track(9, "car", BBox(x1=0, y1=0, x2=5, y2=5), 0.8)

        payload = encode_pose_request(
            "r1", "t/reply", "edge-1", "cam-01", "AAA", [person(4), car]
        )

        assert [t["track_id"] for t in payload["tracks"]] == [4]
        assert decode_tracks(payload["tracks"])[0].bbox.x2 == 40.0

    def test_poses_round_trip(self) -> None:
        poses = {4: pose(4), 7: pose(7, x=50.0)}

        again = decode_poses(json.loads(json.dumps(encode_poses(poses))))

        assert again == poses

    def test_jpeg_round_trip(self) -> None:
        image = jpeg_base64_to_frame(frame_to_jpeg_base64(frame().image))

        assert image.shape == (48, 64, 3)


class FakeLocal:
    def __init__(self) -> None:
        self.calls = 0

    def estimate(self, frame: Frame, tracks: Sequence[Track]) -> dict[int, Pose]:
        self.calls += 1
        return {t.track_id: pose(t.track_id) for t in tracks}


class FakeLink:
    def __init__(
        self, my_cpu: Optional[float], others: dict[str, NodeHeartbeat], reply: Any
    ) -> None:
        self.my_cpu, self.others, self.reply = my_cpu, others, reply
        self.sent: list[tuple[str, dict[str, Any]]] = []

    def load_view(self) -> tuple[Optional[float], dict[str, NodeHeartbeat]]:
        return self.my_cpu, self.others

    def request_poses(
        self, target: str, payload: dict[str, Any], timeout_s: float
    ) -> Any:
        self.sent.append((target, payload))
        return self.reply


def estimator(link: FakeLink, local: FakeLocal) -> OffloadingPoseEstimator:
    return OffloadingPoseEstimator(
        local, link, "edge-1", "parking-nord", "cam-01", encode=lambda image: "JPEG"
    )


class TestOffloadingEstimator:
    def test_overloaded_node_gets_its_poses_from_the_helper(self) -> None:
        reply = {"request_id": "x", "poses": encode_poses({4: pose(4, x=9.0)})}
        link, local = FakeLink(95.0, peers(worker("edge-3", 20.0)), reply), FakeLocal()
        offloading = estimator(link, local)

        result = offloading.estimate(frame(), [person(4)])

        assert result[4].keypoints[0].x == 9.0
        assert local.calls == 0 and offloading.remote_count == 1
        target, payload = link.sent[0]
        assert target == "edge-3"
        assert payload["reply_to"] == "surveillance/parking-nord/cam-01/pose-reply"

    def test_no_answer_in_time_means_local_pose(self) -> None:
        link, local = FakeLink(95.0, peers(worker("edge-3", 20.0)), None), FakeLocal()

        result = estimator(link, local).estimate(frame(), [person(4)])

        assert 4 in result and local.calls == 1

    def test_unreadable_answer_means_local_pose(self) -> None:
        link = FakeLink(95.0, peers(worker("edge-3", 20.0)), {"poses": {"4": [[1, 2]]}})
        local = FakeLocal()

        estimator(link, local).estimate(frame(), [person(4)])

        assert local.calls == 1

    def test_normal_load_stays_local(self) -> None:
        link, local = FakeLink(30.0, peers(worker("edge-3", 5.0)), None), FakeLocal()
        offloading = estimator(link, local)

        offloading.estimate(frame(), [person(4)])
        link.my_cpu = 95.0
        offloading.estimate(frame(), [])  # personne : rien à envoyer

        assert link.sent == [] and local.calls == 2


class FakeClient:
    def __init__(self) -> None:
        self.published: list[tuple[str, str]] = []
        self.subscribed: list[str] = []
        self.on_publish: Any = None

    def publish(
        self, topic: str, payload: str, qos: int = 0, retain: bool = False
    ) -> None:
        self.published.append((topic, payload))
        if self.on_publish:
            self.on_publish(topic, payload)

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


class Message:
    def __init__(self, topic: str, data: Any) -> None:
        self.topic = topic
        self.payload = data if isinstance(data, bytes) else json.dumps(data).encode()


class TestMqttLink:
    def make(self) -> tuple[MqttOffloadLink, FakeClient]:
        link = MqttOffloadLink("127.0.0.1", 1883, "parking-nord", "edge-1", "cam-01")
        client = FakeClient()
        link.client = client  # type: ignore[assignment]
        link._on_connect(client, None, None, 0)
        return link, client

    def test_reads_its_own_cpu_and_the_others(self) -> None:
        link, client = self.make()
        hb = "surveillance/parking-nord/{}/heartbeat"

        link._on_message(
            client,
            None,
            Message(hb.format("edge-1"), worker("edge-1", 93.0).to_payload()),
        )
        link._on_message(
            client,
            None,
            Message(hb.format("edge-3"), worker("edge-3", 12.0).to_payload()),
        )
        link._on_message(client, None, Message(hb.format("edge-2"), b"not json"))

        my_cpu, others = link.load_view()
        assert my_cpu == 93.0 and list(others) == ["edge-3"]
        assert "surveillance/parking-nord/cam-01/pose-reply" in client.subscribed

    def test_request_waits_for_the_matching_reply(self) -> None:
        link, client = self.make()

        def answer(topic: str, payload: str) -> None:
            request = json.loads(payload)
            reply = {"request_id": request["request_id"], "poses": {}}
            threading.Timer(
                0.05, link._on_message, (client, None, Message(link.reply_topic, reply))
            ).start()

        client.on_publish = answer

        reply = link.request_poses("edge-3", {"request_id": "abc"}, timeout_s=2.0)

        assert reply == {"request_id": "abc", "poses": {}}
        assert client.published[0][0] == "surveillance/parking-nord/edge-3/pose-request"

    def test_request_times_out(self) -> None:
        link, _ = self.make()

        assert (
            link.request_poses("edge-3", {"request_id": "lost"}, timeout_s=0.05) is None
        )


class TestServer:
    def request(self) -> dict[str, Any]:
        return encode_pose_request(
            "r9",
            "surveillance/parking-nord/cam-02/pose-reply",
            "edge-2",
            "cam-02",
            frame_to_jpeg_base64(frame().image),
            [person(6)],
        )

    def test_answer_contains_the_poses_of_each_person(self) -> None:
        reply = answer_pose_request(self.request(), FakeLocal(), "edge-3")

        assert reply["request_id"] == "r9" and reply["by_node"] == "edge-3"
        assert decode_poses(reply["poses"])[6] == pose(6)

    def test_server_answers_on_the_reply_topic(self) -> None:
        server = PoseOffloadServer(
            "127.0.0.1", 1883, "parking-nord", "edge-3", FakeLocal
        )
        client = FakeClient()
        server.client = client  # type: ignore[assignment]
        server._on_connect(client, None, None, 0)

        server._on_message(client, None, Message(server.request_topic, self.request()))
        assert server._queue.empty()  # modèle pas prêt : on n'accepte rien

        worker_thread = threading.Thread(target=server._work)
        worker_thread.start()
        server.ready.wait(2)
        server._on_message(client, None, Message(server.request_topic, self.request()))
        server._on_message(client, None, Message(server.request_topic, {"bad": 1}))
        server._on_message(client, None, Message(server.request_topic, b"{oops"))
        server._queue.put(None)
        worker_thread.join(2)

        assert client.subscribed == ["surveillance/parking-nord/edge-3/pose-request"]
        assert [topic for topic, _ in client.published] == [
            "surveillance/parking-nord/cam-02/pose-reply"
        ]
        assert server.served == 1


def test_node_options_for_offloading(tmp_path: Any) -> None:
    from fog_edge.node import build_agent, parse_node_args

    args = parse_node_args(
        [
            "--node",
            "edge-1",
            "--pose",
            "--simulate-cpu",
            "95",
            "--videos-dir",
            str(tmp_path),
        ]
    )
    agent, options = build_agent(args)

    assert options.pose_offload is True
    assert agent.cpu_percent() == 95.0
    assert agent.heartbeat().pose_worker is False  # serveur pas encore prêt
    no = build_agent(parse_node_args(["--node", "edge-1", "--pose", "--no-offload"]))[1]
    assert no.pose_offload is False


def test_monitor_shows_offloading() -> None:
    from fog_edge.mqtt_monitor import MonitorState

    state = MonitorState()
    payload: Mapping[str, Any] = {
        "from_node": "edge-1",
        "camera_id": "cam-01",
        "request_id": "r",
    }
    for i in range(3):
        state.on_message(
            "surveillance/parking-nord/edge-3/pose-request",
            json.dumps(payload).encode(),
            now=i,
        )

    text = state.render("broker", "parking-nord", now=3)

    assert "edge-1 → edge-3  (cam-01)  3 calculs" in text
