"""OpenCV video source adapter supporting local files, USB webcams, and RTSP streams."""

import logging
import time
from datetime import datetime, timezone
from typing import Any, Iterator, Optional
from fog_edge.domain.detection import Frame
from fog_edge.domain.ports import VideoSource

logger = logging.getLogger(__name__)

try:
    import cv2
except ImportError:
    cv2 = None  # type: ignore


class OpenCVSource:
    """Video ingestion adapter built on OpenCV VideoCapture.
    
    Regulates frame rate to FPS_LIMIT (skipping frames rather than accumulating latency).
    Recovers automatically from RTSP connection interruptions.
    """

    def __init__(self, source_uri: str, fps_limit: float = 5.0) -> None:
        if cv2 is None:
            raise RuntimeError("OpenCV (cv2) is required for OpenCVSource adapter.")

        self.source_uri = source_uri
        self.fps_limit = fps_limit
        self.target_interval_s = 1.0 / fps_limit if fps_limit > 0 else 0.0

        self.cv_source, self.source_type = self._parse_source_uri(source_uri)
        self.is_running = True

    def _parse_source_uri(self, uri: str) -> tuple[Any, str]:
        """Parses 'file:path', 'webcam:0', or 'rtsp://...' format."""
        if uri.startswith("file:"):
            return uri[5:], "file"
        elif uri.startswith("webcam:"):
            dev_idx = int(uri[7:])
            return dev_idx, "webcam"
        elif uri.startswith("rtsp://") or uri.startswith("http://"):
            return uri, "stream"
        else:
            # Direct path fallback
            return uri, "file"

    def frames(self) -> Iterator[Frame]:
        """Generator delivering timestamped frames at approximately FPS_LIMIT."""
        frame_idx = 0

        while self.is_running:
            logger.info("Ouverture de la source vidéo (%s): %s", self.source_type, self.source_uri)
            cap = cv2.VideoCapture(self.cv_source)

            if not cap.isOpened():
                logger.error("Échec d'ouverture de la source : %s", self.source_uri)
                if self.source_type == "file":
                    break
                time.sleep(2.0)
                continue

            last_yield_time = time.perf_counter()

            try:
                while self.is_running:
                    ret, raw_image = cap.read()
                    now_perf = time.perf_counter()

                    if not ret:
                        if self.source_type == "file":
                            logger.info("Fin du fichier vidéo atteinte.")
                            break
                        else:
                            logger.warning("Perte de flux vidéo RTSP/webcam, reconnexion dans 2s...")
                            break

                    elapsed = now_perf - last_yield_time
                    if elapsed < self.target_interval_s:
                        # Skip frame to keep pacing without backlog
                        continue

                    last_yield_time = now_perf
                    frame_idx += 1

                    yield Frame(
                        image=raw_image,
                        timestamp=datetime.now(timezone.utc),
                        frame_index=frame_idx,
                    )

            finally:
                cap.release()

            if self.source_type == "file":
                # For file sources, do not loop automatically unless desired
                break

            time.sleep(2.0)

    def stop(self) -> None:
        self.is_running = False

