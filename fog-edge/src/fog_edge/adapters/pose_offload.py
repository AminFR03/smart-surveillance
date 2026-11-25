"""Offloading horizontal de la pose par MQTT.

Côté caméra : `OffloadingPoseEstimator` remplace l'estimateur de pose. Si le nœud de la caméra
est trop chargé et qu'un autre nœud l'est beaucoup moins, l'image (JPEG) et les boîtes partent
vers ce nœud, qui renvoie les 17 points du corps de chaque personne. Pas de réponse à temps :
on calcule sur place (jamais de pose perdue).

Côté nœud : `PoseOffloadServer` écoute `surveillance/{site}/{node}/pose-request`, calcule
la pose avec son propre YOLOv8n-pose et répond sur le topic donné par la caméra.
"""

import base64
import json
import logging
import queue
import threading
import time
import uuid
from typing import Any, Callable, Mapping, Optional, Protocol, Sequence

import cv2
import numpy as np
import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from fog_edge.domain.cluster import NodeHeartbeat, PeerTable
from fog_edge.domain.detection import Frame, Pose, Track
from fog_edge.domain.offload import (
    OFFLOAD_CPU_THRESHOLD,
    OFFLOAD_MIN_GAP,
    choose_pose_helper,
    decode_poses,
    decode_tracks,
    encode_pose_request,
    encode_poses,
    pose_reply_topic,
    pose_request_topic,
)
from fog_edge.domain.ports import PoseEstimator

logger = logging.getLogger(__name__)

REMOTE_TIMEOUT_S = 1.5


class OffloadLink(Protocol):
    """Ce dont l'estimateur a besoin : la charge des nœuds et l'envoi d'une requête."""

    def load_view(self) -> tuple[Optional[float], dict[str, NodeHeartbeat]]: ...

    def request_poses(
        self, target: str, payload: dict[str, Any], timeout_s: float
    ) -> Optional[Mapping[str, Any]]: ...


def frame_to_jpeg_base64(image: Any, quality: int = 80) -> str:
    ok, buffer = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        raise ValueError("encodage JPEG impossible")
    return base64.b64encode(buffer.tobytes()).decode("ascii")


def jpeg_base64_to_frame(data: str) -> Any:
    raw = np.frombuffer(base64.b64decode(data), dtype=np.uint8)
    image = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("image JPEG illisible")
    return image


class OffloadingPoseEstimator:
    """Estimateur de pose qui choisit : calculer ici, ou chez le nœud le moins chargé."""

    def __init__(
        self,
        local: PoseEstimator,
        link: OffloadLink,
        node_id: str,
        site: str,
        camera_id: str,
        threshold: float = OFFLOAD_CPU_THRESHOLD,
        min_gap: float = OFFLOAD_MIN_GAP,
        timeout_s: float = REMOTE_TIMEOUT_S,
        encode: Callable[[Any], str] = frame_to_jpeg_base64,
    ) -> None:
        self.local = local
        self.link = link
        self.node_id = node_id
        self.camera_id = camera_id
        self.reply_to = pose_reply_topic(site, camera_id)
        self.threshold = threshold
        self.min_gap = min_gap
        self.timeout_s = timeout_s
        self.encode = encode
        self.remote_count = 0
        self.local_count = 0
        self._last_target: Optional[str] = None

    def estimate(self, frame: Frame, tracks: Sequence[Track]) -> dict[int, Pose]:
        my_cpu, peers = self.link.load_view()
        target = choose_pose_helper(
            self.node_id, my_cpu, peers, self.threshold, self.min_gap
        )
        self._log_change(target, my_cpu, peers)
        if target is not None and frame.image is not None and tracks:
            poses = self._remote(target, frame, tracks)
            if poses is not None:
                self.remote_count += 1
                return poses
            logger.warning(
                "[%s] pas de réponse de %s à temps : pose calculée sur place",
                self.camera_id,
                target,
            )
        self.local_count += 1
        return self.local.estimate(frame, tracks)

    def _remote(
        self, target: str, frame: Frame, tracks: Sequence[Track]
    ) -> Optional[dict[int, Pose]]:
        payload = encode_pose_request(
            request_id=uuid.uuid4().hex,
            reply_to=self.reply_to,
            from_node=self.node_id,
            camera_id=self.camera_id,
            jpeg_base64=self.encode(frame.image),
            tracks=tracks,
        )
        reply = self.link.request_poses(target, payload, self.timeout_s)
        if reply is None or "poses" not in reply:
            return None
        try:
            return decode_poses(reply["poses"])
        except (KeyError, TypeError, ValueError, IndexError):
            logger.warning(
                "[%s] réponse de pose illisible de %s", self.camera_id, target
            )
            return None

    def _log_change(
        self,
        target: Optional[str],
        my_cpu: Optional[float],
        peers: Mapping[str, NodeHeartbeat],
    ) -> None:
        if target == self._last_target:
            return
        if target is None:
            logger.info(
                "[%s] pose calculée sur place (%s)", self.camera_id, self.node_id
            )
        else:
            logger.warning(
                "[%s] OFFLOADING : %s est chargé (CPU %.0f %%), la pose part vers %s (CPU %.0f %%)",
                self.camera_id,
                self.node_id,
                my_cpu or 0.0,
                target,
                peers[target].cpu_percent or 0.0,
            )
        self._last_target = target


class MqttOffloadLink:
    """Lien MQTT de la caméra : lit les heartbeats (charge) et envoie les requêtes de pose."""

    def __init__(
        self, host: str, port: int, site: str, node_id: str, camera_id: str
    ) -> None:
        self.site = site
        self.node_id = node_id
        self.reply_topic = pose_reply_topic(site, camera_id)
        self._peers = PeerTable()
        self._my_cpu: Optional[float] = None
        self._lock = threading.Lock()
        self._pending: dict[str, tuple[threading.Event, list[Mapping[str, Any]]]] = {}
        self.client = mqtt.Client(
            CallbackAPIVersion.VERSION2, client_id=f"pose-{camera_id}-{node_id}"
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=10)
        self.host, self.port = host, port

    def start(self) -> None:
        self.client.connect_async(self.host, self.port, keepalive=30)
        self.client.loop_start()

    def stop(self) -> None:
        self.client.loop_stop()
        self.client.disconnect()

    def load_view(self) -> tuple[Optional[float], dict[str, NodeHeartbeat]]:
        with self._lock:
            return self._my_cpu, self._peers.alive(time.monotonic())

    def request_poses(
        self, target: str, payload: dict[str, Any], timeout_s: float
    ) -> Optional[Mapping[str, Any]]:
        done = threading.Event()
        box: list[Mapping[str, Any]] = []
        request_id = str(payload["request_id"])
        with self._lock:
            self._pending[request_id] = (done, box)
        try:
            self.client.publish(
                pose_request_topic(self.site, target), json.dumps(payload), qos=0
            )
            return box[0] if done.wait(timeout_s) and box else None
        finally:
            with self._lock:
                self._pending.pop(request_id, None)

    def _on_connect(
        self, client: Any, _u: Any, _f: Any, reason: Any, _p: Any = None
    ) -> None:
        if getattr(reason, "is_failure", False):
            return
        client.subscribe(f"surveillance/{self.site}/+/heartbeat", qos=1)
        client.subscribe(self.reply_topic, qos=0)

    def _on_message(self, _c: Any, _u: Any, message: Any) -> None:
        try:
            data = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(data, dict):
            return
        if message.topic == self.reply_topic:
            with self._lock:
                waiting = self._pending.get(str(data.get("request_id")))
            if waiting is not None:
                waiting[1].append(data)
                waiting[0].set()
            return
        try:
            heartbeat = NodeHeartbeat.from_payload(data)
        except (KeyError, TypeError, ValueError):
            return
        with self._lock:
            if heartbeat.node_id == self.node_id:
                self._my_cpu = heartbeat.cpu_percent if heartbeat.online else None
            else:
                self._peers.update(heartbeat, time.monotonic())


def answer_pose_request(
    payload: Mapping[str, Any], estimator: PoseEstimator, node_id: str
) -> dict[str, Any]:
    """Calcule la pose demandée par une autre caméra et prépare la réponse."""
    started = time.perf_counter()
    image = jpeg_base64_to_frame(str(payload["frame_jpeg_base64"]))
    tracks = decode_tracks(payload.get("tracks") or [])
    frame = Frame(image=image, timestamp=_now())
    poses = estimator.estimate(frame, tracks)
    return {
        "request_id": payload["request_id"],
        "by_node": node_id,
        "poses": encode_poses(poses),
        "elapsed_ms": round((time.perf_counter() - started) * 1000, 1),
    }


def _now() -> Any:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)


class PoseOffloadServer:
    """Côté nœud : calcule la pose pour les caméras des autres nœuds."""

    def __init__(
        self,
        host: str,
        port: int,
        site: str,
        node_id: str,
        estimator_factory: Callable[[], PoseEstimator],
    ) -> None:
        self.node_id = node_id
        self.request_topic = pose_request_topic(site, node_id)
        self._factory = estimator_factory
        self._queue: "queue.Queue[Optional[Mapping[str, Any]]]" = queue.Queue(maxsize=8)
        self.served = 0
        self.ready = threading.Event()
        self.client = mqtt.Client(
            CallbackAPIVersion.VERSION2, client_id=f"pose-server-{node_id}"
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=10)
        self.host, self.port = host, port
        self._worker = threading.Thread(
            target=self._work, name="pose-server", daemon=True
        )

    def start(self) -> None:
        self._worker.start()
        self.client.connect_async(self.host, self.port, keepalive=30)
        self.client.loop_start()

    def stop(self) -> None:
        self._queue.put(None)
        self.client.loop_stop()
        self.client.disconnect()

    def _on_connect(
        self, client: Any, _u: Any, _f: Any, reason: Any, _p: Any = None
    ) -> None:
        if not getattr(reason, "is_failure", False):
            client.subscribe(self.request_topic, qos=0)

    def _on_message(self, _c: Any, _u: Any, message: Any) -> None:
        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(payload, dict) or not self.ready.is_set():
            return  # modèle pas encore chargé : la caméra calculera sur place
        try:
            self._queue.put_nowait(payload)
        except queue.Full:
            logger.warning(
                "[%s] trop de demandes de pose : demande ignorée", self.node_id
            )

    def _work(self) -> None:
        estimator = self._factory()
        self.ready.set()
        logger.info("[%s] serveur de pose prêt (offloading)", self.node_id)
        while True:
            payload = self._queue.get()
            if payload is None:
                return
            try:
                reply = answer_pose_request(payload, estimator, self.node_id)
            except (KeyError, TypeError, ValueError) as exc:
                logger.warning("[%s] demande de pose illisible : %s", self.node_id, exc)
                continue
            self.client.publish(str(payload["reply_to"]), json.dumps(reply), qos=0)
            self.served += 1
            if self.served == 1 or self.served % 50 == 0:
                logger.info(
                    "[%s] pose calculée pour %s (%s) — %d au total",
                    self.node_id,
                    payload.get("camera_id"),
                    payload.get("from_node"),
                    self.served,
                )
