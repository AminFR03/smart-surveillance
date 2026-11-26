"""Les messages des nœuds (heartbeat, demande et réponse de pose) respectent les contrats."""

import json
from pathlib import Path

from jsonschema import Draft7Validator

from fog_edge.domain.cluster import NodeHeartbeat
from fog_edge.domain.detection import BBox, KeyPoint, Pose, Track
from fog_edge.domain.offload import (
    encode_pose_request,
    encode_poses,
    pose_reply_topic,
)

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"


def validator(name: str) -> Draft7Validator:
    return Draft7Validator(json.loads((CONTRACTS / name).read_text(encoding="utf-8")))


def test_heartbeat_and_last_will_follow_the_contract() -> None:
    schema = validator("node-heartbeat.schema.json")
    beat = NodeHeartbeat(
        "edge-2", True, ("cam-02",), ("cam-01", "cam-02"), 41.5, pose_worker=True
    )

    schema.validate(beat.to_payload())
    schema.validate(NodeHeartbeat("edge-2", online=False).to_payload())


def test_pose_request_and_reply_follow_the_contract() -> None:
    person = Track(4, "person", BBox(x1=1, y1=2, x2=30, y2=80), 0.9)
    car = Track(9, "car", BBox(x1=0, y1=0, x2=5, y2=5), 0.8)
    request = encode_pose_request(
        "r1",
        pose_reply_topic("parking-nord", "cam-01"),
        "edge-1",
        "cam-01",
        "/9j/AAA=",
        [person, car],
    )
    pose = Pose(tuple(KeyPoint(float(i), 2.0, 0.9) for i in range(17)), 4)
    reply = {
        "request_id": "r1",
        "by_node": "edge-3",
        "poses": encode_poses({4: pose}),
        "elapsed_ms": 42.0,
    }

    validator("pose-request.schema.json").validate(request)
    validator("pose-reply.schema.json").validate(json.loads(json.dumps(reply)))
