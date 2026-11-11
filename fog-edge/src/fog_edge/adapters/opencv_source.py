"""OpenCV video source adapter supporting local files, USB webcams, and RTSP streams."""

import logging
import math
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import cv2  # dépendance obligatoire de fog-edge (pyproject.toml)

from fog_edge.domain.detection import Frame

logger = logging.getLogger(__name__)

DEFAULT_FILE_FPS = 25.0


class VideoSourceError(RuntimeError):
    """The video source cannot be used (file missing, unreadable codec, camera absent)."""


class OpenCVSource:
    """Video ingestion adapter built on OpenCV VideoCapture.

    - Live sources (webcam, RTSP): regulates frame rate to FPS_LIMIT by skipping frames,
      and reconnects automatically after an interruption.
    - Files: plays the video at its real speed (like a live camera) and samples it at
      FPS_LIMIT. If processing is slower than real time, late frames are dropped, as a real
      camera would, so several virtual cameras stay synchronised with the wall clock.
    """

    def __init__(
        self, source_uri: str, fps_limit: float = 5.0, loop: bool = False
    ) -> None:
        self.source_uri = source_uri
        self.fps_limit = fps_limit
        self.target_interval_s = 1.0 / fps_limit if fps_limit > 0 else 0.0
        self.loop = loop

        self.cv_source, self.source_type = self._parse_source_uri(source_uri)
        self._stop = threading.Event()

    @property
    def is_running(self) -> bool:
        return not self._stop.is_set()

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

    def check(self) -> None:
        """Fails fast, before the pipeline starts, when a video file cannot be read."""
        if self.source_type != "file":
            return
        path = Path(self.cv_source)
        if not path.is_file():
            raise VideoSourceError(f"Vidéo introuvable : {path.resolve()}")
        cap = cv2.VideoCapture(str(path))
        try:
            if not cap.isOpened():
                raise VideoSourceError(
                    f"Vidéo illisible (format ou codec non supporté) : {path}"
                )
            ok, _ = cap.read()
            if not ok:
                raise VideoSourceError(f"Vidéo vide ou corrompue : {path}")
        finally:
            cap.release()

    def frames(self) -> Iterator[Frame]:
        """Generator delivering timestamped frames at approximately FPS_LIMIT."""
        if self.source_type == "file":
            yield from self._file_frames()
        else:
            yield from self._live_frames()

    def _file_frames(self) -> Iterator[Frame]:
        frame_idx = 0
        while self.is_running:
            cap = cv2.VideoCapture(str(self.cv_source))
            if not cap.isOpened():
                logger.error("Échec d'ouverture de la vidéo : %s", self.source_uri)
                return
            video_fps = cap.get(cv2.CAP_PROP_FPS)
            if not video_fps or math.isnan(video_fps) or video_fps <= 0:
                video_fps = DEFAULT_FILE_FPS
            frame_period = 1.0 / video_fps
            logger.info(
                "Lecture de la vidéo %s (%.1f i/s d'origine)", self.cv_source, video_fps
            )

            position = 0
            next_sample_s = 0.0
            started = time.perf_counter()
            try:
                while self.is_running:
                    ok, raw_image = cap.read()
                    if not ok:
                        logger.info("Fin de la vidéo atteinte : %s", self.cv_source)
                        break
                    video_t = position * frame_period
                    position += 1

                    if video_t + 1e-9 < next_sample_s:
                        continue  # échantillonnage à FPS_LIMIT
                    elapsed = time.perf_counter() - started
                    if video_t + frame_period < elapsed:
                        continue  # en retard sur le temps réel : image perdue, comme en direct
                    if video_t > elapsed and self._stop.wait(video_t - elapsed):
                        break  # arrêt demandé pendant l'attente

                    next_sample_s = video_t + self.target_interval_s
                    frame_idx += 1
                    yield Frame(
                        image=raw_image,
                        timestamp=datetime.now(timezone.utc),
                        frame_index=frame_idx,
                    )
            finally:
                cap.release()

            if not self.loop:
                return
            logger.info("Relecture de la vidéo depuis le début (mode boucle)")

    def _live_frames(self) -> Iterator[Frame]:
        frame_idx = 0

        while self.is_running:
            logger.info(
                "Ouverture de la source vidéo (%s): %s",
                self.source_type,
                self.source_uri,
            )
            cap = cv2.VideoCapture(self.cv_source)

            if not cap.isOpened():
                logger.error("Échec d'ouverture de la source : %s", self.source_uri)
                self._stop.wait(2.0)
                continue

            last_yield_time = time.perf_counter()

            try:
                while self.is_running:
                    ret, raw_image = cap.read()
                    now_perf = time.perf_counter()

                    if not ret:
                        logger.warning(
                            "Perte de flux vidéo RTSP/webcam, reconnexion dans 2s..."
                        )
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

            self._stop.wait(2.0)

    def stop(self) -> None:
        self._stop.set()
