"""Offloading horizontal de la pose : un nœud trop chargé confie le calcul au nœud le moins chargé.

Règle (la même sur tous les nœuds) :
- on ne décharge que si MON nœud dépasse `threshold` % de CPU ;
- on choisit un nœud vivant qui sait calculer la pose (`pose_worker`) et qui est au moins
  `min_gap` points plus bas que moi ; le moins chargé gagne (égalité : le plus petit nom) ;
- sinon on calcule sur place.
Le format des messages (requête / réponse) est ici aussi, sans dépendance externe.
"""

from typing import Any, Mapping, Optional, Sequence

from fog_edge.domain.cluster import NodeHeartbeat
from fog_edge.domain.detection import BBox, KeyPoint, Pose, Track

OFFLOAD_CPU_THRESHOLD = 80.0
OFFLOAD_MIN_GAP = 20.0


def choose_pose_helper(
    me: str,
    my_cpu: Optional[float],
    peers: Mapping[str, NodeHeartbeat],
    threshold: float = OFFLOAD_CPU_THRESHOLD,
    min_gap: float = OFFLOAD_MIN_GAP,
) -> Optional[str]:
    """Nœud à qui confier la pose, ou None pour la calculer sur place."""
    if my_cpu is None or my_cpu < threshold:
        return None
    candidates = [
        (hb.cpu_percent, node_id)
        for node_id, hb in peers.items()
        if node_id != me
        and hb.online
        and hb.pose_worker
        and hb.cpu_percent is not None
        and hb.cpu_percent <= my_cpu - min_gap
    ]
    return min(candidates)[1] if candidates else None


def pose_request_topic(site: str, node_id: str) -> str:
    return f"surveillance/{site}/{node_id}/pose-request"


def pose_reply_topic(site: str, camera_id: str) -> str:
    return f"surveillance/{site}/{camera_id}/pose-reply"


def encode_pose_request(
    request_id: str,
    reply_to: str,
    from_node: str,
    camera_id: str,
    jpeg_base64: str,
    tracks: Sequence[Track],
) -> dict[str, Any]:
    return {
        "request_id": request_id,
        "reply_to": reply_to,
        "from_node": from_node,
        "camera_id": camera_id,
        "frame_jpeg_base64": jpeg_base64,
        "tracks": [t.to_dict() for t in tracks if t.label == "person"],
    }


def decode_tracks(items: Sequence[Mapping[str, Any]]) -> list[Track]:
    tracks = []
    for item in items:
        x1, y1, x2, y2 = (float(v) for v in item["bbox"])
        tracks.append(
            Track(
                track_id=int(item["track_id"]),
                label=item.get("label", "person"),
                bbox=BBox(x1=x1, y1=y1, x2=x2, y2=y2),
                confidence=float(item.get("confidence", 1.0)),
            )
        )
    return tracks


def encode_poses(poses: Mapping[int, Pose]) -> dict[str, list[list[float]]]:
    return {
        str(track_id): [[k.x, k.y, k.confidence] for k in pose.keypoints]
        for track_id, pose in poses.items()
    }


def decode_poses(data: Mapping[str, Sequence[Sequence[float]]]) -> dict[int, Pose]:
    poses: dict[int, Pose] = {}
    for key, points in data.items():
        track_id = int(key)
        keypoints = tuple(
            KeyPoint(x=float(p[0]), y=float(p[1]), confidence=float(p[2]))
            for p in points
        )
        poses[track_id] = Pose(keypoints=keypoints, track_id=track_id)
    return poses
