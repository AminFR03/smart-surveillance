"""Prometheus metrics instrumentation for fog-edge surveillance node."""

import logging

from fog_edge.domain.ports import MetricsCollector

logger = logging.getLogger(__name__)

try:
    from prometheus_client import Counter, Gauge, Histogram, start_http_server
except ImportError:
    Counter = None  # type: ignore
    Gauge = None  # type: ignore
    Histogram = None  # type: ignore
    start_http_server = None  # type: ignore


class EdgeMetrics(MetricsCollector):
    """Exposes Prometheus metrics on HTTP port 9100."""

    def __init__(self, port: int = 9100) -> None:
        self.port = port

        if Counter is not None:
            self._frames_total = Counter(
                "frames_processed_total",
                "Total number of video frames ingested and processed",
            )
            self._fps = Gauge(
                "fps", "Current processing frame rate in frames per second"
            )
            self._inference_ms = Histogram(
                "inference_ms",
                "Inference and pipeline latency in milliseconds",
                buckets=[5, 10, 20, 50, 100, 200, 500, 1000],
            )
            self._active_tracks = Gauge(
                "active_tracks", "Number of actively tracked entities in current frame"
            )
            self._pose_active_seconds = Counter(
                "pose_active_seconds_total",
                "Total cumulative seconds spent running pose estimation",
            )
            self._candidates_total = Counter(
                "candidates_published_total",
                "Total candidate events published to hub",
                ["type"],
            )
            self._outbox_size = Gauge(
                "outbox_size",
                "Current count of unacknowledged candidate events in SQLite outbox",
            )
            self._mqtt_connected = Gauge(
                "mqtt_connected",
                "MQTT connection status to fog-hub broker (1 = connected, 0 = disconnected)",
            )
            self._source_up = Gauge(
                "source_up", "Video source availability (1 = active stream, 0 = broken)"
            )
        else:
            logger.warning("prometheus_client non disponible. Métriques désactivées.")

    def start_server(self) -> None:
        """Starts background Prometheus metrics HTTP server."""
        if start_http_server is not None:
            try:
                start_http_server(self.port)
                logger.info(
                    "Serveur de métriques Prometheus démarré sur :%d/metrics", self.port
                )
            except Exception as e:
                logger.warning(
                    "Impossible de démarrer le serveur de métriques sur :%d (%s)",
                    self.port,
                    e,
                )

    def record_frame(self, inference_ms: float, active_tracks: int) -> None:
        if Counter is not None:
            self._frames_total.inc()
            self._inference_ms.observe(inference_ms)
            self._active_tracks.set(active_tracks)

    def record_candidate(self, candidate_type: str) -> None:
        if Counter is not None:
            self._candidates_total.labels(type=candidate_type).inc()

    def update_fps(self, fps: float) -> None:
        if Counter is not None:
            self._fps.set(fps)

    def set_mqtt_connected(self, connected: bool) -> None:
        if Counter is not None:
            self._mqtt_connected.set(1 if connected else 0)

    def set_source_up(self, up: bool) -> None:
        if Counter is not None:
            self._source_up.set(1 if up else 0)

    def set_outbox_size(self, size: int) -> None:
        if Counter is not None:
            self._outbox_size.set(size)

    def record_pose_active_seconds(self, duration_s: float) -> None:
        if Counter is not None:
            self._pose_active_seconds.inc(duration_s)
