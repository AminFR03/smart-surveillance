"""Main entry point wiring and executing the fog-edge camera pipeline.

`run_camera(config)` est le seul pipeline caméra du projet : il sert au nœud fog-edge
(conteneur, variables d'environnement) comme aux caméras virtuelles de la simulation.
"""

import logging
import os
import signal
import sys
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from threading import BrokenBarrierError
from typing import Any, Optional, Protocol

import yaml

from fog_edge.adapters.ffmpeg_clip_exporter import FfmpegClipExporter
from fog_edge.adapters.local_alarm import create_alarm
from fog_edge.adapters.mjpeg_stream import MjpegStream
from fog_edge.adapters.mqtt_publisher import MqttPublisher
from fog_edge.adapters.opencv_display import MultiDisplay, OpenCVDisplay
from fog_edge.adapters.opencv_source import OpenCVSource, VideoSourceError
from fog_edge.adapters.sqlite_buffer import SqliteOutbox
from fog_edge.application.export_clip import ExportClipUseCase
from fog_edge.application.process_frame import ProcessFrameUseCase
from fog_edge.application.publish_buffered import PublishBufferedUseCase
from fog_edge.application.run_pose_on_trigger import RunPoseOnTriggerUseCase
from fog_edge.config import EdgeConfig
from fog_edge.domain.ports import FrameDisplay, PoseEstimator, StartBarrier
from fog_edge.domain.ring_buffer import RingBuffer
from fog_edge.domain.trigger import PoseTrigger
from fog_edge.domain.zones import ZoneChecker, parse_zones_dict
from fog_edge.metrics import EdgeMetrics

logger = logging.getLogger("fog_edge")

try:
    import cv2
except ImportError:
    cv2 = None  # type: ignore[assignment]

EXIT_OK = 0
EXIT_RUNTIME_ERROR = 1
EXIT_STARTUP_ERROR = 2


class CameraStartupError(RuntimeError):
    """The camera cannot start (video, model, outbox…). The message says what to fix."""


class StopSignal(Protocol):
    def is_set(self) -> bool: ...


def encode_frame_to_jpeg(frame: Any) -> bytes:
    """Encodes a Frame's raw ndarray to compressed JPEG bytes."""
    if cv2 is None or frame.image is None:
        return b""
    # Downscale for ring buffer if larger than 720p to save memory
    h, w = frame.image.shape[:2]
    img_to_encode = frame.image
    if w > 1280:
        scale = 1280.0 / w
        img_to_encode = cv2.resize(frame.image, (1280, int(h * scale)))

    success, encoded = cv2.imencode(
        ".jpg", img_to_encode, [int(cv2.IMWRITE_JPEG_QUALITY), 80]
    )
    return encoded.tobytes() if success else b""


@dataclass
class CameraPipeline:
    """Every adapter of one camera, already wired to the use cases."""

    camera_id: str
    video_source: Any
    publisher: Any
    process_frame: Any
    metrics: Any
    publish_buffered: Optional[PublishBufferedUseCase] = None
    outbox: Optional[Any] = None


def build_pipeline(config: EdgeConfig, *, loop_video: bool = False) -> CameraPipeline:
    """Builds the camera pipeline; raises CameraStartupError with a clear message."""
    # 1. Source vidéo d'abord : une vidéo absente doit échouer avant de charger YOLO.
    video_source = OpenCVSource(
        source_uri=config.source, fps_limit=config.fps_limit, loop=loop_video
    )
    try:
        video_source.check()
    except VideoSourceError as exc:
        raise CameraStartupError(str(exc)) from exc

    # 2. Métriques (optionnelles : un port déjà pris ne bloque pas la caméra)
    metrics = EdgeMetrics(port=config.metrics_port)
    metrics.start_server()

    # 3. Zones
    zones = []
    if config.zones_file and os.path.isfile(config.zones_file):
        try:
            with open(config.zones_file, "r", encoding="utf-8") as zf:
                zones = parse_zones_dict(
                    yaml.safe_load(zf), input_size=config.input_size
                )
            logger.info("%d zones chargées depuis %s", len(zones), config.zones_file)
        except Exception as e:
            logger.error("Erreur de lecture du fichier de zones : %s", e)
    zone_checker = ZoneChecker(zones=zones)

    # 4. Tampon circulaire et persistance
    ring_buffer = RingBuffer(
        max_seconds=config.buffer_seconds,
        max_frames=int(config.buffer_seconds * config.fps_limit * 1.5),
    )
    try:
        outbox = SqliteOutbox(db_path=config.outbox_path)
    except Exception as exc:
        raise CameraStartupError(
            f"Outbox SQLite inutilisable ({config.outbox_path}) : {exc}"
        ) from exc
    metrics.set_outbox_size(outbox.count_pending())

    # 5. Export de clips sur demande du hub
    export_clip_use_case = ExportClipUseCase(
        ring_buffer=ring_buffer,
        clip_exporter=FfmpegClipExporter(fps=config.fps_limit),
    )

    def on_clip_request(request_data: dict) -> None:
        try:
            from_ts = datetime.fromisoformat(
                request_data.get("from", "").replace("Z", "+00:00")
            )
            to_ts = datetime.fromisoformat(
                request_data.get("to", "").replace("Z", "+00:00")
            )
            clip_path = export_clip_use_case.execute(
                request_id=request_data.get("request_id", ""),
                event_id=request_data.get("event_id", ""),
                from_ts=from_ts,
                to_ts=to_ts,
            )
            logger.info("Clip généré sur requête du Hub : %s", clip_path)
        except Exception as err:
            logger.error("Erreur lors de l'export de clip sur requête : %s", err)

    # 6. Alarme locale et MQTT
    local_alarm = create_alarm(mode=config.alarm_mode)
    mqtt_publisher = MqttPublisher(
        host=config.mqtt_host,
        port=config.mqtt_port,
        site=config.site,
        camera_id=config.camera_id,
        fog_node=config.fog_node,
        outbox_storage=outbox,
        on_clip_request_cb=on_clip_request,
    )
    mqtt_publisher.set_fps_estimate(config.fps_limit)

    # 7. Modèles IA
    try:
        from fog_edge.adapters.yolo_tracker import YoloTracker

        tracker = YoloTracker(
            model_path=config.model_det_path,
            tracker_config=config.tracker_config,
            confidence=config.confidence,
            input_size=config.input_size,
        )
        tracker.warmup()
    except Exception as exc:
        raise CameraStartupError(
            f"Modèle de détection non chargé ({config.model_det_path}) : {str(exc).rstrip('.')}. "
            "Installez ultralytics et lancez scripts/download_models.sh."
        ) from exc

    pose_estimator: Optional[PoseEstimator] = None
    run_pose_use_case = None
    if config.pose_enabled:
        try:
            from fog_edge.adapters.yolo_pose import YoloPoseEstimator

            local_pose = YoloPoseEstimator(
                model_path=config.model_pose_path,
                confidence=config.confidence,
                input_size=config.input_size,
            )
            local_pose.warmup()
            pose_estimator = local_pose
        except Exception as exc:
            raise CameraStartupError(
                f"Modèle de pose non chargé ({config.model_pose_path}) : {str(exc).rstrip('.')}. "
                "Lancez scripts/download_models.sh ou mettez POSE_ENABLED=false."
            ) from exc
        if config.pose_offload:
            pose_estimator = _with_offloading(local_pose, config)
        run_pose_use_case = RunPoseOnTriggerUseCase(
            camera_id=config.camera_id,
            pose_estimator=pose_estimator,
            candidate_publisher=mqtt_publisher,
            local_alarm=local_alarm,
            ring_buffer=ring_buffer,
            metrics=metrics,
        )

    process_frame = ProcessFrameUseCase(
        camera_id=config.camera_id,
        tracker=tracker,
        track_publisher=mqtt_publisher,
        candidate_publisher=mqtt_publisher,
        pose_estimator=pose_estimator,
        ring_buffer=ring_buffer,
        pose_trigger=PoseTrigger(
            pose_window_s=config.pose_window_s, cooldown_s=5.0, distance_threshold=1.0
        ),
        zone_checker=zone_checker,
        local_alarm=local_alarm,
        metrics=metrics,
        run_pose_use_case=run_pose_use_case,
        jpeg_encoder=encode_frame_to_jpeg,
    )

    return CameraPipeline(
        camera_id=config.camera_id,
        video_source=video_source,
        publisher=mqtt_publisher,
        process_frame=process_frame,
        metrics=metrics,
        publish_buffered=PublishBufferedUseCase(
            outbox=outbox, candidate_publisher=mqtt_publisher, metrics=metrics
        ),
        outbox=outbox,
    )


def _with_offloading(local_pose: PoseEstimator, config: EdgeConfig) -> PoseEstimator:
    """Offloading horizontal : la pose part vers le noeud le moins charge si le notre sature."""
    from fog_edge.adapters.pose_offload import MqttOffloadLink, OffloadingPoseEstimator

    link = MqttOffloadLink(
        config.mqtt_host,
        config.mqtt_port,
        config.site,
        config.fog_node,
        config.camera_id,
    )
    link.start()
    logger.info(
        "[%s] offloading de la pose actif (seuil CPU %.0f %%)",
        config.camera_id,
        config.offload_cpu_threshold,
    )
    return OffloadingPoseEstimator(
        local=local_pose,
        link=link,
        node_id=config.fog_node,
        site=config.site,
        camera_id=config.camera_id,
        threshold=config.offload_cpu_threshold,
    )


def run_pipeline(
    pipeline: CameraPipeline,
    *,
    display: Optional[FrameDisplay] = None,
    start_barrier: Optional[StartBarrier] = None,
    stop_event: Optional[StopSignal] = None,
    mqtt_wait_s: float = 5.0,
    barrier_timeout_s: float = 120.0,
) -> int:
    """Runs the capture loop until the end of the video, a stop request or a fatal error."""
    stop = stop_event or threading.Event()
    publisher = pipeline.publisher
    source = pipeline.video_source
    cam = pipeline.camera_id

    publisher.connect()
    if publisher.wait_until_connected(mqtt_wait_s):
        logger.info("[%s] Connecté au broker MQTT", cam)
    else:
        logger.warning(
            "[%s] Broker MQTT injoignable : la caméra détecte quand même, les pistes ne sont pas "
            "publiées (QoS 0) et la reconnexion est automatique.",
            cam,
        )

    if start_barrier is not None:
        logger.info("[%s] Prête, attente des autres caméras...", cam)
        try:
            start_barrier.wait(timeout=barrier_timeout_s)
        except BrokenBarrierError:
            logger.warning(
                "[%s] Une autre caméra n'a pas démarré : démarrage sans synchronisation.",
                cam,
            )

    flusher_stop = threading.Event()
    if pipeline.publish_buffered is not None and pipeline.outbox is not None:
        threading.Thread(
            target=_flush_outbox_forever,
            args=(pipeline, flusher_stop),
            name=f"outbox-{cam}",
            daemon=True,
        ).start()

    logger.info("[%s] Démarrage de la boucle de traitement d'images", cam)
    pipeline.metrics.set_source_up(True)
    exit_code = EXIT_OK
    fps = 0.0
    fps_counter = 0
    t_fps_start = time.perf_counter()
    try:
        for frame in source.frames():
            if stop.is_set():
                logger.info("[%s] Arrêt demandé", cam)
                break
            tracks = pipeline.process_frame.execute(frame)

            fps_counter += 1
            elapsed_fps = time.perf_counter() - t_fps_start
            if elapsed_fps >= 2.0:
                fps = fps_counter / elapsed_fps
                pipeline.metrics.update_fps(fps)
                publisher.set_fps_estimate(fps)
                fps_counter = 0
                t_fps_start = time.perf_counter()

            if display is not None and not display.show(frame, tracks, fps):
                logger.info("[%s] Fenêtre fermée par l'utilisateur", cam)
                break
        else:
            logger.info("[%s] Fin de la vidéo", cam)
    except Exception as e:
        logger.critical(
            "[%s] Erreur fatale dans la boucle de vision : %s", cam, e, exc_info=True
        )
        exit_code = EXIT_RUNTIME_ERROR
    finally:
        flusher_stop.set()
        source.stop()
        if display is not None:
            display.close()
        pipeline.metrics.set_source_up(False)
        publisher.disconnect()
        logger.info("[%s] Caméra arrêtée", cam)
    return exit_code


def _flush_outbox_forever(pipeline: CameraPipeline, stop: threading.Event) -> None:
    outbox, publish_buffered = pipeline.outbox, pipeline.publish_buffered
    assert outbox is not None and publish_buffered is not None
    while not stop.wait(5.0):
        if pipeline.publisher.is_connected and outbox.count_pending() > 0:
            flushed = publish_buffered.execute()
            if flushed > 0:
                logger.info(
                    "[%s] %d messages hors ligne republiés au Hub.",
                    pipeline.camera_id,
                    flushed,
                )


def run_camera(
    config: EdgeConfig,
    *,
    display: bool = False,
    stream_port: Optional[int] = None,
    stream_host: str = "127.0.0.1",
    loop_video: bool = False,
    start_barrier: Optional[StartBarrier] = None,
    stop_event: Optional[StopSignal] = None,
) -> int:
    """Builds and runs one camera. Returns an exit code (0 = normal end).

    display : fenêtre OpenCV ; stream_port : flux MJPEG pour le tableau de bord.
    """
    logger.info(
        "Caméra %s (site %s, nœud %s) — source %s, %s i/s",
        config.camera_id,
        config.site,
        config.fog_node,
        config.source,
        config.fps_limit,
    )
    try:
        pipeline = build_pipeline(config, loop_video=loop_video)
    except CameraStartupError as exc:
        logger.error("[%s] Démarrage impossible : %s", config.camera_id, exc)
        if start_barrier is not None:
            start_barrier.abort()  # les autres caméras ne l'attendent pas indéfiniment
        return EXIT_STARTUP_ERROR
    return run_pipeline(
        pipeline,
        display=_build_display(config.camera_id, display, stream_port, stream_host),
        start_barrier=start_barrier,
        stop_event=stop_event,
    )


def _build_display(
    camera_id: str,
    window: bool,
    stream_port: Optional[int],
    stream_host: str,
) -> Optional[FrameDisplay]:
    # Les zones interdites ne sont pas dessinées sur l'image : le hub les applique quand même.
    displays: list[FrameDisplay] = []
    if window:
        displays.append(OpenCVDisplay(camera_id))
    if stream_port is not None:
        try:
            displays.append(MjpegStream(camera_id, stream_port, host=stream_host))
        except OSError as exc:  # port déjà pris : la caméra continue sans flux
            logger.warning(
                "[%s] Flux vidéo impossible sur le port %s (%s)",
                camera_id,
                stream_port,
                exc,
            )
    if not displays:
        return None
    return displays[0] if len(displays) == 1 else MultiDisplay(displays)


def configure_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    )


def main() -> None:
    configure_logging()
    logger.info("=== Démarrage du nœud Fog-Edge ===")
    config = EdgeConfig.from_env()
    stop = threading.Event()

    def sig_handler(sig: int, _frame: Any) -> None:
        logger.info("Signal d'arrêt reçu (%s). Arrêt du pipeline...", sig)
        stop.set()

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)
    stream_port = os.getenv("STREAM_PORT")  # facultatif : flux MJPEG pour l'opérateur
    sys.exit(
        run_camera(
            config,
            stream_port=int(stream_port) if stream_port else None,
            stream_host=os.getenv("STREAM_HOST", "127.0.0.1"),
            stop_event=stop,
        )
    )


if __name__ == "__main__":
    main()
