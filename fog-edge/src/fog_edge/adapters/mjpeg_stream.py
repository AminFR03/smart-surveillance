"""Flux vidéo MJPEG d'une caméra (image annotée) pour le tableau de bord.

    http://<hôte>:<port>/stream.mjpg   flux continu (balise <img> du navigateur)
    http://<hôte>:<port>/snapshot.jpg  dernière image
    http://<hôte>:<port>/health        état JSON : images envoyées, i/s

Attention vie privée : ce flux montre la vidéo. Il est fait pour la démonstration et
l'opérateur sur site ; par défaut il n'écoute que sur 127.0.0.1 (ce PC).
"""

import json
import logging
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Optional, Sequence

import cv2  # obligatoire ici : encodage JPEG des images

from fog_edge.adapters.opencv_display import Polygon, annotate
from fog_edge.domain.detection import Frame, Track

logger = logging.getLogger(__name__)

BOUNDARY = "frame"


class MjpegStream:
    """FrameDisplay that serves the annotated camera frames over HTTP (MJPEG)."""

    def __init__(
        self,
        camera_id: str,
        port: int,
        host: str = "127.0.0.1",
        max_width: int = 960,
        quality: int = 70,
        zones: Sequence[Polygon] = (),
    ) -> None:
        self.camera_id = camera_id
        self.zones = list(zones)
        self.max_width = max_width
        self.quality = quality
        self.fps = 0.0
        self._jpeg: Optional[bytes] = None
        self._sequence = 0
        self._closed = False
        self._changed = threading.Condition()

        self._server = ThreadingHTTPServer((host, port), _make_handler(self))
        self._server.daemon_threads = True
        self._thread = threading.Thread(
            target=self._server.serve_forever, name=f"mjpeg-{camera_id}", daemon=True
        )
        self._thread.start()
        logger.info(
            "[%s] Flux vidéo pour le tableau de bord : http://%s:%d/stream.mjpg",
            camera_id,
            host,
            self.port,
        )

    @property
    def port(self) -> int:
        return int(self._server.server_address[1])

    @property
    def frames_sent(self) -> int:
        return self._sequence

    def show(self, frame: Frame, tracks: Sequence[Track], fps: float) -> bool:
        if frame.image is None:
            return True
        image = annotate(frame.image, tracks, self.camera_id, fps, self.zones)
        height, width = image.shape[:2]
        if width > self.max_width:
            image = cv2.resize(
                image, (self.max_width, int(height * self.max_width / width))
            )
        ok, encoded = cv2.imencode(
            ".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), self.quality]
        )
        if ok:
            self.fps = fps
            self.publish(encoded.tobytes())
        return True

    def publish(self, jpeg: bytes) -> None:
        with self._changed:
            self._jpeg = jpeg
            self._sequence += 1
            self._changed.notify_all()

    def wait_for_frame(self, after: int, timeout: float) -> tuple[int, Optional[bytes]]:
        """Blocks until a frame newer than `after` exists (or timeout / close)."""
        with self._changed:
            self._changed.wait_for(
                lambda: self._sequence > after or self._closed, timeout=timeout
            )
            return self._sequence, self._jpeg

    @property
    def closed(self) -> bool:
        return self._closed

    def health(self) -> dict[str, Any]:
        return {
            "camera_id": self.camera_id,
            "frames": self._sequence,
            "fps": round(self.fps, 1),
        }

    def latest(self) -> Optional[bytes]:
        return self._jpeg

    def close(self) -> None:
        with self._changed:
            self._closed = True
            self._changed.notify_all()
        self._server.shutdown()
        self._server.server_close()


def _make_handler(stream: MjpegStream) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (nom imposé par http.server)
            path = self.path.split("?", 1)[0]
            if path == "/stream.mjpg":
                self._stream()
            elif path == "/snapshot.jpg":
                self._snapshot()
            elif path == "/health":
                self._send(
                    200, "application/json", json.dumps(stream.health()).encode()
                )
            else:
                self._send(404, "text/plain", b"not found")

        def _headers(self, status: int, content_type: str) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-cache, no-store")
            self.send_header("Access-Control-Allow-Origin", "*")

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self._headers(status, content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _snapshot(self) -> None:
            jpeg = stream.latest()
            if jpeg is None:
                self._send(503, "text/plain", b"no frame yet")
            else:
                self._send(200, "image/jpeg", jpeg)

        def _stream(self) -> None:
            self._headers(200, f"multipart/x-mixed-replace; boundary={BOUNDARY}")
            self.end_headers()
            seen = 0
            try:
                while not stream.closed:
                    seen, jpeg = stream.wait_for_frame(seen, timeout=5.0)
                    if jpeg is None:
                        continue
                    self.wfile.write(
                        f"--{BOUNDARY}\r\nContent-Type: image/jpeg\r\n"
                        f"Content-Length: {len(jpeg)}\r\n\r\n".encode()
                    )
                    self.wfile.write(jpeg)
                    self.wfile.write(b"\r\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass  # le navigateur a fermé l'onglet

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass  # pas une ligne de log par requête

    return Handler
