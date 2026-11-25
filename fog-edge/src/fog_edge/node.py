"""Nœud fog-edge distribué : ses caméras + heartbeat + reprise des caméras d'un nœud en panne.

    python simulation/node.py --node edge-2 --backup cam-01 cam-03 --loop --pose \\
        --mqtt-host 192.168.1.10 --stream-host 0.0.0.0

- lance ses caméras principales (CAMERAS : cam-02 appartient à edge-2, etc.) ;
- publie toutes les 2 s `surveillance/{site}/{node}/heartbeat` (vivant, caméras, CPU) ;
- écoute les heartbeats des autres nœuds ; si un nœud tombe, le nœud de secours le moins chargé
  reprend sa caméra (règle commune dans `fog_edge.domain.cluster`) ;
- last will MQTT : si ce nœud meurt sans prévenir, le broker annonce « offline » à sa place.
"""

import argparse
import json
import logging
import multiprocessing
import os
import signal
import threading
import time
from dataclasses import dataclass, field, replace
from multiprocessing.process import BaseProcess
from multiprocessing.synchronize import Event
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Protocol, Sequence

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from fog_edge.domain.cluster import (
    HEARTBEAT_PERIOD_S,
    NodeHeartbeat,
    PeerTable,
    desired_cameras,
)
from fog_edge.domain.offload import OFFLOAD_CPU_THRESHOLD
from fog_edge.virtual_cameras import (
    CAMERAS,
    SimulationOptions,
    build_parser,
    camera_process,
    options_from_args,
    threads_per_camera,
)

logger = logging.getLogger("fog_edge.node")

PRIMARY_OF: dict[str, str] = {cam.camera_id: cam.fog_node for cam in CAMERAS.values()}
NODES: tuple[str, ...] = tuple(sorted(set(PRIMARY_OF.values())))
MQTT_KEEPALIVE_S = (
    4  # last will envoyé par le broker environ 6 s après une panne brutale
)
STOP_TIMEOUT_S = 15.0


def heartbeat_topic(site: str, node_id: str) -> str:
    return f"surveillance/{site}/{node_id}/heartbeat"


# --------------------------------------------------------------------------- caméras


class CameraRunner(Protocol):
    def start(self, camera_id: str) -> None: ...
    def stop(self, camera_id: str) -> None: ...
    def running(self) -> frozenset[str]: ...
    def stopping(self) -> frozenset[str]: ...
    def reap(self) -> list[tuple[str, Optional[int], bool]]: ...
    def stop_all(self) -> None: ...


def node_camera_entry(camera_id: str, options: SimulationOptions, stop: Event) -> None:
    """Corps du processus d'une caméra : s'arrête aussi si le nœud parent meurt."""
    threading.Thread(target=_stop_when_parent_dies, args=(stop,), daemon=True).start()
    raise SystemExit(camera_process(camera_id, options, None, stop))


def _stop_when_parent_dies(stop: Event) -> None:
    parent = multiprocessing.parent_process()
    while parent is not None and not stop.is_set():
        if not parent.is_alive():
            stop.set()  # nœud tué : ses caméras s'arrêtent avec lui
            return
        time.sleep(1.0)


class ProcessCameraRunner:
    """Une caméra = un processus (comme simulation/main.py), lancé et arrêté à la demande."""

    def __init__(
        self,
        options: SimulationOptions,
        target: Callable[..., None] = node_camera_entry,
    ) -> None:
        self._options = options
        self._target = target
        self._ctx = multiprocessing.get_context("spawn")
        self._cameras: dict[str, tuple[BaseProcess, Event]] = {}

    def start(self, camera_id: str) -> None:
        if camera_id in self._cameras:
            return
        stop = self._ctx.Event()
        process = self._ctx.Process(
            target=self._target,
            args=(camera_id, self._options, stop),
            name=camera_id,
        )
        process.start()
        self._cameras[camera_id] = (process, stop)

    def stop(self, camera_id: str) -> None:
        if camera_id in self._cameras:
            self._cameras[camera_id][1].set()

    def running(self) -> frozenset[str]:
        return frozenset(c for c, (p, _) in self._cameras.items() if p.is_alive())

    def stopping(self) -> frozenset[str]:
        return frozenset(c for c, (_, stop) in self._cameras.items() if stop.is_set())

    def reap(self) -> list[tuple[str, Optional[int], bool]]:
        """Caméras terminées depuis le dernier appel : (caméra, code de sortie, arrêt demandé)."""
        ended = []
        for camera_id, (process, stop) in list(self._cameras.items()):
            if not process.is_alive():
                process.join(timeout=0)
                ended.append((camera_id, process.exitcode, stop.is_set()))
                del self._cameras[camera_id]
        return ended

    def stop_all(self) -> None:
        for _, stop in self._cameras.values():
            stop.set()
        for camera_id, (process, _) in self._cameras.items():
            process.join(timeout=STOP_TIMEOUT_S)
            if process.is_alive():
                logger.warning("[%s] ne s'arrête pas, arrêt forcé", camera_id)
                process.terminate()
                process.join()
        self._cameras.clear()


# --------------------------------------------------------------------------- agent


@dataclass
class NodeAgent:
    """Décide quelles caméras ce nœud fait tourner, à partir des heartbeats des pairs."""

    node_id: str
    primaries: frozenset[str]
    backups: frozenset[str]
    runner: CameraRunner
    primary_of: Mapping[str, str] = field(default_factory=lambda: dict(PRIMARY_OF))
    peers: PeerTable = field(default_factory=PeerTable)
    grace_s: float = (
        4.0  # au démarrage : le temps de recevoir les heartbeats des autres
    )
    retry_after_s: float = 15.0  # une caméra qui plante n'est pas relancée en boucle
    cpu_percent: Callable[[], Optional[float]] = lambda: None
    pose_worker: Callable[[], bool] = lambda: False  # sert la pose aux autres
    _started_at: Optional[float] = None
    _retry_at: dict[str, float] = field(default_factory=dict)
    _alive_before: set[str] = field(default_factory=set)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def capable(self) -> frozenset[str]:
        return self.primaries | self.backups

    def on_heartbeat(self, payload: Mapping[str, Any], now: float) -> None:
        try:
            heartbeat = NodeHeartbeat.from_payload(payload)
        except (KeyError, TypeError, ValueError):
            logger.warning("Heartbeat illisible ignoré : %s", payload)
            return
        if heartbeat.node_id == self.node_id:
            return
        with self._lock:
            self.peers.update(heartbeat, now)

    def heartbeat(self, online: bool = True) -> NodeHeartbeat:
        return NodeHeartbeat(
            node_id=self.node_id,
            online=online,
            running=tuple(sorted(self.runner.running())) if online else (),
            capable=tuple(sorted(self.capable)),
            cpu_percent=self.cpu_percent() if online else None,
            pose_worker=self.pose_worker() if online else False,
        )

    def tick(self, now: float) -> bool:
        """Une décision. Retourne True si une caméra a été lancée ou arrêtée."""
        if self._started_at is None:
            self._started_at = now
        self._handle_ended_cameras(now)
        with self._lock:
            alive = self.peers.alive(now)
            known = self.peers.known()
        self._log_peer_changes(alive)
        if now - self._started_at < self.grace_s:
            return False

        running = self.runner.running()
        wanted = desired_cameras(
            self.node_id, self.capable, running, self.primary_of, alive, known
        )
        wanted = {c for c in wanted if self._retry_at.get(c, 0.0) <= now}
        changed = False
        for camera_id in sorted(wanted - running):
            self._log_start(camera_id)
            self.runner.start(camera_id)
            changed = True
        for camera_id in sorted(running - wanted - self.runner.stopping()):
            self._log_stop(camera_id, alive)
            self.runner.stop(camera_id)
            changed = True
        return changed

    def _handle_ended_cameras(self, now: float) -> None:
        for camera_id, code, asked in self.runner.reap():
            if asked or code == 0:
                logger.info("[%s] %s arrêtée", self.node_id, camera_id)
                continue
            self._retry_at[camera_id] = now + self.retry_after_s
            logger.warning(
                "[%s] %s s'est arrêtée en erreur (code %s) : nouvel essai dans %.0f s",
                self.node_id,
                camera_id,
                code,
                self.retry_after_s,
            )

    def _log_peer_changes(self, alive: Mapping[str, NodeHeartbeat]) -> None:
        now_alive = set(alive)
        for node_id in sorted(now_alive - self._alive_before):
            logger.info("[%s] nœud %s EN LIGNE", self.node_id, node_id)
        for node_id in sorted(self._alive_before - now_alive):
            logger.warning("[%s] nœud %s HORS LIGNE (panne ?)", self.node_id, node_id)
        self._alive_before = now_alive

    def _log_start(self, camera_id: str) -> None:
        primary = self.primary_of.get(camera_id)
        if primary == self.node_id:
            logger.info("[%s] lance sa caméra %s", self.node_id, camera_id)
        else:
            logger.warning(
                "[%s] REPRISE : %s est hors ligne, je lance sa caméra %s",
                self.node_id,
                primary,
                camera_id,
            )

    def _log_stop(self, camera_id: str, alive: Mapping[str, NodeHeartbeat]) -> None:
        primary = self.primary_of.get(camera_id)
        if primary in alive:
            logger.info(
                "[%s] %s est revenu : je lui rends la caméra %s",
                self.node_id,
                primary,
                camera_id,
            )
        else:
            logger.info(
                "[%s] %s tourne déjà ailleurs : j'arrête mon doublon",
                self.node_id,
                camera_id,
            )


# --------------------------------------------------------------------------- MQTT


class MqttNodeLink:
    """Publie le heartbeat de ce nœud et reçoit ceux des autres (broker du fog-hub)."""

    def __init__(
        self,
        host: str,
        port: int,
        site: str,
        node_id: str,
        on_heartbeat: Callable[[Mapping[str, Any]], None],
    ) -> None:
        self.host, self.port = host, port
        self.topic = heartbeat_topic(site, node_id)
        self._subscription = heartbeat_topic(site, "+")
        self._on_heartbeat = on_heartbeat
        self.client = mqtt.Client(
            CallbackAPIVersion.VERSION2, client_id=f"node-{node_id}"
        )
        offline = NodeHeartbeat(node_id=node_id, online=False).to_payload()
        self.client.will_set(self.topic, json.dumps(offline), qos=1, retain=True)
        self.client.reconnect_delay_set(min_delay=1, max_delay=10)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def connect(self) -> None:
        self.client.connect_async(self.host, self.port, keepalive=MQTT_KEEPALIVE_S)
        self.client.loop_start()

    def publish(self, heartbeat: NodeHeartbeat) -> None:
        self.client.publish(
            self.topic, json.dumps(heartbeat.to_payload()), qos=1, retain=True
        )

    def close(self, offline: NodeHeartbeat) -> None:
        try:
            info = self.client.publish(
                self.topic, json.dumps(offline.to_payload()), qos=1, retain=True
            )
            if self.client.is_connected():
                info.wait_for_publish(timeout=2.0)
        finally:
            self.client.loop_stop()
            self.client.disconnect()

    def _on_connect(
        self, client: Any, _u: Any, _f: Any, reason: Any, _p: Any = None
    ) -> None:
        if getattr(reason, "is_failure", False):
            logger.error("Connexion MQTT refusée : %s", reason)
            return
        logger.info(
            "Connecté au broker %s:%s, écoute de %s",
            self.host,
            self.port,
            self._subscription,
        )
        client.subscribe(self._subscription, qos=1)

    def _on_message(self, _c: Any, _u: Any, message: mqtt.MQTTMessage) -> None:
        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if isinstance(payload, dict):
            self._on_heartbeat(payload)


# --------------------------------------------------------------------------- lancement


def run_node(
    agent: NodeAgent,
    link: MqttNodeLink,
    stop: threading.Event,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    link.connect()
    last_beat = float("-inf")
    try:
        while not stop.is_set():
            now = clock()
            changed = agent.tick(now)
            if changed or now - last_beat >= HEARTBEAT_PERIOD_S:
                link.publish(agent.heartbeat())
                last_beat = now
            stop.wait(1.0)
    finally:
        logger.info("[%s] arrêt du nœud : ses caméras s'arrêtent", agent.node_id)
        agent.runner.stop_all()
        link.close(agent.heartbeat(online=False))
        logger.info("[%s] nœud arrêté (offline annoncé aux autres)", agent.node_id)
    return 0


def parse_node_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = build_parser(__doc__ or "")
    parser.add_argument(
        "--node", required=True, choices=NODES, help="ce nœud, ex. edge-2"
    )
    parser.add_argument(
        "--backup",
        nargs="*",
        choices=list(CAMERAS),
        default=[],
        help="caméras que ce nœud peut reprendre si leur nœud tombe (il faut leur vidéo)",
    )
    parser.add_argument(
        "--no-offload",
        action="store_true",
        help="pas d'offloading de la pose (ni envoyer, ni calculer pour les autres)",
    )
    parser.add_argument(
        "--offload-threshold",
        type=float,
        default=OFFLOAD_CPU_THRESHOLD,
        help="CPU (%%) au-dessus duquel la pose part vers un nœud moins chargé",
    )
    parser.add_argument(
        "--simulate-cpu",
        type=float,
        default=None,
        help="démo : annoncer ce CPU (%%) au lieu du vrai, pour simuler un nœud surchargé",
    )
    return parser.parse_args(argv)


def build_agent(args: argparse.Namespace) -> tuple[NodeAgent, SimulationOptions]:
    options = replace(
        options_from_args(args),
        node_id=args.node,
        pose_offload=args.pose and not args.no_offload,
        offload_cpu_threshold=args.offload_threshold,
    )
    primaries = frozenset(c for c, node in PRIMARY_OF.items() if node == args.node)
    backups = set()
    for camera_id in args.backup:
        video = Path(options.videos_dir) / CAMERAS[camera_id].video_file
        if camera_id in primaries:
            continue
        if not video.is_file():
            logger.warning(
                "Secours %s ignoré : vidéo introuvable (%s)", camera_id, video
            )
            continue
        backups.add(camera_id)
    if options.torch_threads is None:
        options = replace(
            options, torch_threads=threads_per_camera(len(primaries) + len(backups))
        )
    agent = NodeAgent(
        node_id=args.node,
        primaries=primaries,
        backups=frozenset(backups),
        runner=ProcessCameraRunner(options),
        cpu_percent=(
            _cpu_percent
            if args.simulate_cpu is None
            else (lambda: float(args.simulate_cpu))
        ),
    )
    return agent, options


def _cpu_percent() -> Optional[float]:
    try:
        import psutil  # type: ignore[import-untyped]
    except ImportError:
        return None
    return float(psutil.cpu_percent(interval=None))


def main(argv: Optional[Sequence[str]] = None) -> int:
    from fog_edge.main import configure_logging

    configure_logging()
    args = parse_node_args(argv)
    agent, options = build_agent(args)
    logger.info(
        "[%s] nœud démarré (pid %d) — caméras : %s ; secours : %s",
        agent.node_id,
        os.getpid(),
        ", ".join(sorted(agent.primaries)) or "aucune",
        ", ".join(sorted(agent.backups)) or "aucun",
    )
    link = MqttNodeLink(
        options.mqtt_host,
        options.mqtt_port,
        options.site,
        agent.node_id,
        lambda payload: agent.on_heartbeat(payload, time.monotonic()),
    )
    server = start_pose_server(options) if options.pose_offload else None
    if server is not None:
        agent.pose_worker = server.ready.is_set
    if args.simulate_cpu is not None:
        logger.warning(
            "[%s] DÉMO : CPU annoncé = %.0f %% (simulé)",
            agent.node_id,
            args.simulate_cpu,
        )
    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    try:
        return run_node(agent, link, stop)
    finally:
        if server is not None:
            server.stop()


def start_pose_server(options: SimulationOptions) -> Any:
    """Serveur de pose du nœud : calcule la pose pour les caméras des nœuds surchargés."""
    from fog_edge.adapters.pose_offload import PoseOffloadServer

    def make_estimator() -> Any:
        from fog_edge.adapters.yolo_pose import YoloPoseEstimator
        from fog_edge.virtual_cameras import FOG_EDGE_DIR, _limit_torch_threads

        _limit_torch_threads(options.torch_threads or 2)
        estimator = YoloPoseEstimator(
            model_path=str(FOG_EDGE_DIR / "models" / "yolov8n-pose.pt"),
            confidence=options.confidence,
        )
        estimator.warmup()
        return estimator

    server = PoseOffloadServer(
        options.mqtt_host,
        options.mqtt_port,
        options.site,
        options.node_id or "edge-?",
        make_estimator,
    )
    server.start()
    return server
