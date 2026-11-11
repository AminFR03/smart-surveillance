"""Main entry point wiring and executing the fog-edge camera pipeline."""

import logging
import os
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import yaml

from fog_edge.adapters.ffmpeg_clip_exporter import FfmpegClipExporter
from fog_edge.adapters.local_alarm import create_alarm
from fog_edge.adapters.mqtt_publisher import MqttPublisher
from fog_edge.adapters.opencv_source import OpenCVSource
from fog_edge.adapters.sqlite_buffer import SqliteOutbox
from fog_edge.adapters.yolo_pose import YoloPoseEstimator
from fog_edge.adapters.yolo_tracker import YoloTracker
from fog_edge.application.export_clip import ExportClipUseCase
from fog_edge.application.process_frame import ProcessFrameUseCase
from fog_edge.application.publish_buffered import PublishBufferedUseCase
from fog_edge.application.run_pose_on_trigger import RunPoseOnTriggerUseCase
from fog_edge.config import EdgeConfig
from fog_edge.domain.ring_buffer import RingBuffer
from fog_edge.domain.trigger import PoseTrigger
from fog_edge.domain.zones import ZoneChecker, parse_zones_dict
from fog_edge.metrics import EdgeMetrics

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
)
logger = logging.getLogger("fog_edge")

try:
    import cv2
except ImportError:
    cv2 = None


def encode_frame_to_jpeg(frame) -> bytes:
    """Encodes a Frame's raw ndarray to compressed JPEG bytes."""
    if cv2 is None or frame.image is None:
        return b""
    # Downscale for ring buffer if larger than 720p to save memory
    h, w = frame.image.shape[:2]
    img_to_encode = frame.image
    if w > 1280:
        scale = 1280.0 / w
        img_to_encode = cv2.resize(frame.image, (1280, int(h * scale)))

    success, encoded = cv2.imencode(".jpg", img_to_encode, [int(cv2.IMWRITE_JPEG_QUALITY), 80])
    return encoded.tobytes() if success else b""


def main() -> None:
    logger.info("=== Démarrage du nœud Fog-Edge ===")

    # 1. Configuration
    config = EdgeConfig.from_env()
    logger.info(
        "Caméra: %s (Site: %s, Nœud: %s), Source: %s, FPS: %s",
        config.camera_id, config.site, config.fog_node, config.source, config.fps_limit
    )

    # 2. Métriques
    metrics = EdgeMetrics(port=config.metrics_port)
    metrics.start_server()

    # 3. Zones
    zones = []
    if config.zones_file and os.path.isfile(config.zones_file):
        try:
            with open(config.zones_file, "r", encoding="utf-8") as zf:
                data = yaml.safe_load(zf)
                zones = parse_zones_dict(data, input_size=config.input_size)
            logger.info("%d zones chargées depuis %s", len(zones), config.zones_file)
        except Exception as e:
            logger.error("Erreur de lecture du fichier de zones : %s", e)
    zone_checker = ZoneChecker(zones=zones)

    # 4. Tampon circulaire et persistance
    ring_buffer = RingBuffer(
        max_seconds=config.buffer_seconds,
        max_frames=int(config.buffer_seconds * config.fps_limit * 1.5)
    )
    outbox = SqliteOutbox(db_path=config.outbox_path)
    metrics.set_outbox_size(outbox.count_pending())

    # 5. Export de clips
    clip_exporter = FfmpegClipExporter(fps=config.fps_limit)
    export_clip_use_case = ExportClipUseCase(
        ring_buffer=ring_buffer,
        clip_exporter=clip_exporter,
    )

    def on_clip_request(request_data: dict) -> None:
        try:
            req_id = request_data.get("request_id", "")
            evt_id = request_data.get("event_id", "")
            from_str = request_data.get("from", "")
            to_str = request_data.get("to", "")

            # Parse ISO 8601 timestamps
            from_ts = datetime.fromisoformat(from_str.replace("Z", "+00:00"))
            to_ts = datetime.fromisoformat(to_str.replace("Z", "+00:00"))

            clip_path = export_clip_use_case.execute(
                request_id=req_id,
                event_id=evt_id,
                from_ts=from_ts,
                to_ts=to_ts,
            )
            logger.info("Clip généré sur requête du Hub : %s", clip_path)
        except Exception as err:
            logger.error("Erreur lors de l'export de clip sur requête : %s", err)

    # 6. Alarme locale
    local_alarm = create_alarm(mode=config.alarm_mode)

    # 7. Adaptateur MQTT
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
    mqtt_publisher.connect()

    # 8. Modèles IA
    tracker = YoloTracker(
        model_path=config.model_det_path,
        tracker_config=config.tracker_config,
        confidence=config.confidence,
        input_size=config.input_size,
    )

    pose_estimator = YoloPoseEstimator(
        model_path=config.model_pose_path,
        confidence=config.confidence,
        input_size=config.input_size,
    )

    pose_trigger = PoseTrigger(
        pose_window_s=config.pose_window_s,
        cooldown_s=5.0,
        distance_threshold=1.0,
    )

    run_pose_use_case = RunPoseOnTriggerUseCase(
        camera_id=config.camera_id,
        pose_estimator=pose_estimator,
        candidate_publisher=mqtt_publisher,
        local_alarm=local_alarm,
        ring_buffer=ring_buffer,
        metrics=metrics,
    )

    publish_buffered_use_case = PublishBufferedUseCase(
        outbox=outbox,
        candidate_publisher=mqtt_publisher,
        metrics=metrics,
    )

    process_frame_use_case = ProcessFrameUseCase(
        camera_id=config.camera_id,
        tracker=tracker,
        track_publisher=mqtt_publisher,
        candidate_publisher=mqtt_publisher,
        pose_estimator=pose_estimator,
        ring_buffer=ring_buffer,
        pose_trigger=pose_trigger,
        zone_checker=zone_checker,
        local_alarm=local_alarm,
        metrics=metrics,
        run_pose_use_case=run_pose_use_case,
        jpeg_encoder=encode_frame_to_jpeg,
    )

    # 9. Source vidéo
    video_source = OpenCVSource(source_uri=config.source, fps_limit=config.fps_limit)

    # Arrêt propre
    running = True

    def sig_handler(sig, frame):
        nonlocal running
        logger.info("Signal d'arrêt reçu (%s). Arrêt du pipeline...", sig)
        running = False
        video_source.stop()

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    # 10. Boucle de rejeu des messages hors ligne
    def background_outbox_flusher():
        while running:
            time.sleep(5.0)
            if mqtt_publisher.is_connected and outbox.count_pending() > 0:
                logger.info("Reconnexion détectée : vidage de l'outbox...")
                flushed = publish_buffered_use_case.execute()
                if flushed > 0:
                    logger.info("%d messages hors ligne republiés au Hub.", flushed)

    flusher_thread = threading.Thread(target=background_outbox_flusher, daemon=True)
    flusher_thread.start()

    # 11. Boucle principale de capture et traitement
    logger.info("Démarrage de la boucle de traitement d'images...")
    metrics.set_source_up(True)

    fps_counter = 0
    t_fps_start = time.perf_counter()

    try:
        for frame in video_source.frames():
            if not running:
                break

            process_frame_use_case.execute(frame)
            fps_counter += 1

            # Calcul régulier du FPS
            elapsed_fps = time.perf_counter() - t_fps_start
            if elapsed_fps >= 2.0:
                cur_fps = fps_counter / elapsed_fps
                metrics.update_fps(cur_fps)
                mqtt_publisher.set_fps_estimate(cur_fps)
                fps_counter = 0
                t_fps_start = time.perf_counter()

    except Exception as e:
        logger.critical("Erreur fatale dans la boucle de vision : %s", e, exc_info=True)
    finally:
        metrics.set_source_up(False)
        mqtt_publisher.disconnect()
        logger.info("=== Arrêt complet du nœud Fog-Edge ===")


if __name__ == "__main__":
    main()

