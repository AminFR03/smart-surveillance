"""Images clés : le hub demande la dernière image à chaque caméra (GET /snapshot.jpg).

Le flux est servi par fog-edge (adapters/mjpeg_stream.py). L'image est déjà réduite
(960 px max, JPEG 70 %), donc sous la limite de 150 Ko du contrat d'alerte.
"""

import base64
import logging
import urllib.error
import urllib.request
from typing import Sequence

logger = logging.getLogger(__name__)

MAX_JPEG_BYTES = 150 * 1024
JPEG_MAGIC = b"\xff\xd8\xff"


class HttpSnapshotSource:
    def __init__(self, urls: dict[str, str], timeout_s: float = 1.0) -> None:
        self.urls = urls
        self.timeout_s = timeout_s

    def keyframes(self, camera_ids: Sequence[str]) -> list[str]:
        frames: list[str] = []
        for camera_id in camera_ids:
            url = self.urls.get(camera_id)
            if url is None:
                continue
            try:
                with urllib.request.urlopen(url, timeout=self.timeout_s) as response:
                    jpeg = response.read(MAX_JPEG_BYTES + 1)
            except (urllib.error.URLError, OSError) as exc:
                logger.debug("[%s] pas d'image clé (%s)", camera_id, exc)
                continue
            if jpeg.startswith(JPEG_MAGIC) and len(jpeg) <= MAX_JPEG_BYTES:
                frames.append(base64.b64encode(jpeg).decode("ascii"))
        return frames


def parse_snapshot_urls(value: str) -> dict[str, str]:
    """ "cam-01=http://h:8101/snapshot.jpg,cam-02=..." -> {"cam-01": "...", ...}"""
    urls: dict[str, str] = {}
    for entry in value.split(","):
        camera_id, _, url = entry.strip().partition("=")
        if camera_id and url:
            urls[camera_id.strip()] = url.strip()
    return urls
