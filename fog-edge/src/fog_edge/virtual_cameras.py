"""Caméras virtuelles : trois fichiers vidéo rejoués comme trois caméras de parking.

Chaque caméra virtuelle est le **même pipeline** que le nœud fog-edge réel (`run_camera`) :
YOLOv8n + ByteTrack, publication des pistes au fog-hub par MQTT
(`surveillance/{site}/{camera_id}/tracks`, contrat `contracts/track-event.schema.json`).
Seule la source change : une vidéo de `eval/videos/` au lieu d'un flux RTSP.
Aucune règle comportementale ici : elles sont dans le fog-hub.
"""

import argparse
import logging
import multiprocessing
import os
import signal
from dataclasses import dataclass, replace
from multiprocessing.synchronize import Barrier, Event
from pathlib import Path
from typing import Callable, Optional, Sequence

from fog_edge.config import EdgeConfig

logger = logging.getLogger("fog_edge.virtual_cameras")

FOG_EDGE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_VIDEOS_DIR = FOG_EDGE_DIR.parent / "eval" / "videos"
# Zones de la scène des vidéos par défaut (EPFL Campus, 360 x 288) ; le fog-hub lit les mêmes.
DEFAULT_ZONES_DIR = FOG_EDGE_DIR / "config" / "epfl"
STOP_TIMEOUT_S = 15.0


@dataclass(frozen=True)
class VirtualCamera:
    camera_id: str  # identifiant du contrat : ^[a-z0-9][a-z0-9-]{0,62}$
    fog_node: str
    video_file: str
    metrics_port: int
    stream_port: int  # flux MJPEG pour le tableau de bord


CAMERAS: dict[str, VirtualCamera] = {
    "cam-01": VirtualCamera("cam-01", "edge-1", "cam01.mp4", 9101, 8101),
    "cam-02": VirtualCamera("cam-02", "edge-2", "cam02.mp4", 9102, 8102),
    "cam-03": VirtualCamera("cam-03", "edge-3", "cam03.mp4", 9103, 8103),
}


@dataclass(frozen=True)
class SimulationOptions:
    videos_dir: Path = DEFAULT_VIDEOS_DIR
    zones_dir: Path = DEFAULT_ZONES_DIR
    site: str = "parking-nord"
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883
    fps: float = 5.0
    confidence: float = 0.4
    model: str = str(FOG_EDGE_DIR / "models" / "yolov8n.pt")
    display: bool = False  # fenêtres OpenCV (--windows)
    stream: bool = True  # flux MJPEG vers le tableau de bord (--no-stream pour couper)
    stream_host: str = "127.0.0.1"  # 0.0.0.0 pour voir les caméras depuis un autre PC
    loop: bool = False
    pose: bool = False  # candidats violence / personne au sol pour le hub
    cameras: tuple[str, ...] = tuple(CAMERAS)  # caméras lancées par simulation/main.py
    torch_threads: Optional[int] = (
        None  # threads CPU par caméra ; None = choix de PyTorch
    )
    node_id: Optional[str] = (
        None  # nœud qui fait tourner la caméra (None = son principal)
    )
    pose_offload: bool = False  # offloading horizontal de la pose (mode nœuds)
    offload_cpu_threshold: float = 80.0


def config_for(camera: VirtualCamera, options: SimulationOptions) -> EdgeConfig:
    """Configuration of the real fog-edge pipeline for one virtual camera."""
    node = options.node_id or camera.fog_node
    config = EdgeConfig(
        site=options.site,
        camera_id=camera.camera_id,
        fog_node=node,
        source=f"file:{Path(options.videos_dir) / camera.video_file}",
        fps_limit=options.fps,
        confidence=options.confidence,
        tracker_config=str(FOG_EDGE_DIR / "config" / "bytetrack.yaml"),
        zones_file=str(Path(options.zones_dir) / f"{camera.camera_id}.zones.yaml"),
        mqtt_host=options.mqtt_host,
        mqtt_port=options.mqtt_port,
        pose_enabled=options.pose,  # pose sur déclenchement seulement (--pose)
        pose_offload=options.pose and options.pose_offload,
        offload_cpu_threshold=options.offload_cpu_threshold,
        outbox_path=str(
            FOG_EDGE_DIR / ".data" / f"outbox-{camera.camera_id}-{node}.db"
        ),
        metrics_port=camera.metrics_port,
        model_det_path=options.model,
        model_pose_path=str(FOG_EDGE_DIR / "models" / "yolov8n-pose.pt"),
    )
    config.validate()
    return config


def camera_process(
    camera_id: str,
    options: SimulationOptions,
    start_barrier: Optional[Barrier] = None,
    stop_event: Optional[Event] = None,
) -> int:
    """Body of one camera process (also used by camera_0X.py when run alone)."""
    from fog_edge.main import configure_logging, run_camera

    configure_logging()
    if stop_event is not None:
        # Ctrl+C est géré par le lanceur, qui demande l'arrêt à toutes les caméras.
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    if options.torch_threads:
        _limit_torch_threads(options.torch_threads)
    return run_camera(
        config_for(CAMERAS[camera_id], options),
        display=options.display,
        stream_port=CAMERAS[camera_id].stream_port if options.stream else None,
        stream_host=options.stream_host,
        loop_video=options.loop,
        start_barrier=start_barrier,
        stop_event=stop_event,
    )


def threads_per_camera(camera_count: int, cpu_count: Optional[int] = None) -> int:
    cpus = cpu_count or os.cpu_count() or 1
    return max(1, cpus // max(1, camera_count))


def _limit_torch_threads(threads: int) -> None:
    try:
        import torch
    except ImportError:
        return
    torch.set_num_threads(threads)


def _process_entry(
    target: Callable[..., int],
    camera_id: str,
    options: SimulationOptions,
    start_barrier: Barrier,
    stop_event: Event,
) -> None:
    raise SystemExit(target(camera_id, options, start_barrier, stop_event))


def launch_cameras(
    camera_ids: Sequence[str],
    options: SimulationOptions,
    target: Callable[..., int] = camera_process,
    stop_event: Optional[Event] = None,
) -> int:
    """Starts one process per camera, released together by a barrier, and stops them
    cleanly on Ctrl+C. Returns 0 only if every camera ended normally."""
    if options.torch_threads is None:
        # Partage des cœurs : sinon chaque PyTorch prend tout le CPU et les caméras ralentissent.
        options = replace(options, torch_threads=threads_per_camera(len(camera_ids)))
    ctx = multiprocessing.get_context("spawn")  # identique sous Windows, Linux et macOS
    barrier = ctx.Barrier(len(camera_ids))
    stop = stop_event or ctx.Event()
    processes = [
        ctx.Process(
            target=_process_entry,
            args=(target, camera_id, options, barrier, stop),
            name=camera_id,
        )
        for camera_id in camera_ids
    ]
    for process in processes:
        process.start()
    logger.info("%d caméras lancées : %s", len(processes), ", ".join(camera_ids))

    try:
        while any(process.is_alive() for process in processes):
            for process in processes:
                process.join(timeout=0.5)
    except KeyboardInterrupt:
        logger.info("Ctrl+C : arrêt propre des caméras...")
    finally:
        stop.set()
        for process in processes:
            process.join(timeout=STOP_TIMEOUT_S)
            if process.is_alive():
                logger.warning("[%s] ne s'arrête pas, arrêt forcé", process.name)
                process.terminate()
                process.join()

    codes = {process.name: process.exitcode for process in processes}
    for name, code in codes.items():
        logger.info("[%s] terminée (code %s)", name, code)
    return 0 if all(code == 0 for code in codes.values()) else 1


def build_parser(description: str = "") -> argparse.ArgumentParser:
    """Options communes aux caméras virtuelles et aux nœuds (simulation/node.py)."""
    defaults = SimulationOptions()
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--videos-dir",
        type=Path,
        default=defaults.videos_dir,
        help="dossier des vidéos cam01.mp4, cam02.mp4, cam03.mp4",
    )
    parser.add_argument(
        "--zones-dir",
        type=Path,
        default=defaults.zones_dir,
        help="dossier des fichiers <camera_id>.zones.yaml (zones interdites)",
    )
    parser.add_argument("--site", default=defaults.site)
    parser.add_argument(
        "--mqtt-host", default=defaults.mqtt_host, help="broker MQTT du fog-hub"
    )
    parser.add_argument("--mqtt-port", type=int, default=defaults.mqtt_port)
    parser.add_argument(
        "--fps", type=float, default=defaults.fps, help="images analysées par seconde"
    )
    parser.add_argument("--confidence", type=float, default=defaults.confidence)
    parser.add_argument("--model", default=defaults.model, help="poids YOLOv8n")
    parser.add_argument(
        "--pose",
        action="store_true",
        help="pose YOLOv8n-pose quand 2 personnes sont proches (candidats pour le hub)",
    )
    parser.add_argument(
        "--windows",
        action="store_true",
        help="ouvrir aussi une fenêtre OpenCV par caméra",
    )
    parser.add_argument(
        "--no-display", action="store_true", help=argparse.SUPPRESS
    )  # ancien nom, conservé : les fenêtres sont désormais fermées par défaut
    parser.add_argument(
        "--no-stream",
        action="store_true",
        help="ne pas diffuser les caméras au tableau de bord (ports 8101-8103)",
    )
    parser.add_argument(
        "--stream-host",
        default=defaults.stream_host,
        help="adresse d'écoute du flux (0.0.0.0 = visible depuis le réseau)",
    )
    parser.add_argument(
        "--loop", action="store_true", help="rejouer la vidéo en boucle"
    )
    parser.add_argument(
        "--torch-threads",
        type=int,
        default=None,
        help="threads CPU par caméra (défaut : cœurs / nombre de caméras)",
    )
    return parser


def options_from_args(args: argparse.Namespace) -> SimulationOptions:
    return replace(
        SimulationOptions(),
        videos_dir=args.videos_dir,
        zones_dir=args.zones_dir,
        site=args.site,
        mqtt_host=args.mqtt_host,
        mqtt_port=args.mqtt_port,
        fps=args.fps,
        confidence=args.confidence,
        model=args.model,
        display=args.windows and not args.no_display,
        stream=not args.no_stream,
        stream_host=args.stream_host,
        pose=args.pose,
        loop=args.loop,
        torch_threads=args.torch_threads,
    )


def parse_options(
    argv: Optional[Sequence[str]] = None, description: str = ""
) -> SimulationOptions:
    parser = build_parser(description)
    parser.add_argument(
        "--cameras",
        nargs="+",
        choices=list(CAMERAS),
        default=list(SimulationOptions().cameras),
        help="caméras à lancer (main.py), ex. --cameras cam-01 cam-02",
    )
    args = parser.parse_args(argv)
    return replace(options_from_args(args), cameras=tuple(dict.fromkeys(args.cameras)))
