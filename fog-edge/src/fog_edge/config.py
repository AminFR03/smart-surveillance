"""Configuration management for fog-edge node parsed from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class EdgeConfig:
    """Strongly-typed runtime configuration for a fog-edge camera instance."""

    site: str
    camera_id: str
    fog_node: str
    source: str
    fps_limit: float = 5.0
    input_size: int = 640
    confidence: float = 0.4
    tracker_config: str = "config/bytetrack.yaml"
    zones_file: str = "config/cam-01.zones.yaml"
    mqtt_host: str = "127.0.0.1"
    mqtt_port: int = 1883
    pose_enabled: bool = True
    pose_window_s: float = 3.0
    buffer_seconds: float = 10.0
    outbox_path: str = "/data/outbox.db"
    alarm_mode: str = "console"
    metrics_port: int = 9100
    model_det_path: str = "models/yolov8n.pt"
    model_pose_path: str = "models/yolov8n-pose.pt"
    pose_offload: bool = False  # confier la pose au noeud le moins charge si surcharge
    offload_cpu_threshold: float = 80.0

    @classmethod
    def from_env(cls) -> "EdgeConfig":
        """Builds configuration from environment variables with sensible defaults."""
        site = os.getenv("SITE", "parking-nord").strip()
        camera_id = os.getenv("CAMERA_ID", "cam-01").strip()
        fog_node = os.getenv("FOG_NODE", "edge-1").strip()
        source = os.getenv("SOURCE", "file:samples/person.mp4").strip()

        fps_limit = float(os.getenv("FPS_LIMIT", "5.0"))
        input_size = int(os.getenv("INPUT_SIZE", "640"))
        confidence = float(os.getenv("CONFIDENCE", "0.4"))
        tracker_config = os.getenv("TRACKER", "config/bytetrack.yaml").strip()
        zones_file = os.getenv("ZONES_FILE", "config/cam-01.zones.yaml").strip()

        mqtt_host = os.getenv("MQTT_HOST", "127.0.0.1").strip()
        mqtt_port = int(os.getenv("MQTT_PORT", "1883"))

        pose_enabled = os.getenv("POSE_ENABLED", "true").lower() in ("true", "1", "yes")
        pose_window_s = float(os.getenv("POSE_WINDOW_S", "3.0"))
        buffer_seconds = float(os.getenv("BUFFER_SECONDS", "10.0"))

        outbox_path = os.getenv("OUTBOX_PATH", "/data/outbox.db").strip()
        alarm_mode = os.getenv("ALARM_MODE", "console").strip()
        metrics_port = int(os.getenv("METRICS_PORT", "9100"))

        model_det = os.getenv("MODEL_DET_PATH", "models/yolov8n.pt").strip()
        model_pose = os.getenv("MODEL_POSE_PATH", "models/yolov8n-pose.pt").strip()

        cfg = cls(
            site=site,
            camera_id=camera_id,
            fog_node=fog_node,
            source=source,
            fps_limit=fps_limit,
            input_size=input_size,
            confidence=confidence,
            tracker_config=tracker_config,
            zones_file=zones_file,
            mqtt_host=mqtt_host,
            mqtt_port=mqtt_port,
            pose_enabled=pose_enabled,
            pose_window_s=pose_window_s,
            buffer_seconds=buffer_seconds,
            outbox_path=outbox_path,
            alarm_mode=alarm_mode,
            metrics_port=metrics_port,
            model_det_path=model_det,
            model_pose_path=model_pose,
            pose_offload=os.getenv("POSE_OFFLOAD", "false").lower()
            in ("true", "1", "yes"),
            offload_cpu_threshold=float(os.getenv("OFFLOAD_CPU_THRESHOLD", "80")),
        )
        cfg.validate()
        return cfg

    def validate(self) -> None:
        """Validates configuration values and raises ValueError with clear diagnostics."""
        if not self.site:
            raise ValueError("Configuration error: SITE must be set.")
        if not self.camera_id:
            raise ValueError("Configuration error: CAMERA_ID must be set.")
        if not self.fog_node:
            raise ValueError("Configuration error: FOG_NODE must be set.")
        if not self.source:
            raise ValueError(
                "Configuration error: SOURCE must be set (e.g. file:..., webcam:..., rtsp://...)."
            )
        if self.fps_limit <= 0:
            raise ValueError(
                f"Configuration error: FPS_LIMIT must be positive, got {self.fps_limit}"
            )
        if self.input_size not in (320, 640, 1280):
            raise ValueError(
                f"Configuration error: INPUT_SIZE should be 320, 640 or 1280, got {self.input_size}"
            )
        if not (0.0 < self.confidence < 1.0):
            raise ValueError(
                f"Configuration error: CONFIDENCE must be in ]0, 1[, got {self.confidence}"
            )
        if self.buffer_seconds < 1.0:
            raise ValueError(
                f"Configuration error: BUFFER_SECONDS must be >= 1.0, got {self.buffer_seconds}"
            )
