"""Images clés : le hub demande la dernière image à chaque caméra (GET /snapshot.jpg).

Le flux est servi par fog-edge (adapters/mjpeg_stream.py). L'image est déjà réduite
(960 px max, JPEG 70 %), donc sous la limite de 150 Ko du contrat d'alerte.

Une caméra peut avoir plusieurs adresses séparées par « | » (une par PC) : si son nœud
tombe, un autre nœud la reprend et sert le flux chez lui. On essaie les adresses dans
l'ordre et on garde la première image valide.
"""

import base64
import logging
import urllib.error
import urllib.request
from typing import Optional, Sequence

logger = logging.getLogger(__name__)

MAX_JPEG_BYTES = 150 * 1024
JPEG_MAGIC = b"\xff\xd8\xff"
URL_SEPARATOR = "|"


class HttpSnapshotSource:
    def __init__(self, urls: dict[str, str], timeout_s: float = 1.0) -> None:
        self.urls = urls
        self.timeout_s = timeout_s

    def keyframes(self, camera_ids: Sequence[str]) -> list[str]:
        frames: list[str] = []
        for camera_id in camera_ids:
            urls = self.urls.get(camera_id)
            if urls is None:
                continue
            for url in camera_addresses(urls):
                jpeg = self._fetch(camera_id, url)
                if jpeg is not None:
                    frames.append(base64.b64encode(jpeg).decode("ascii"))
                    break
        return frames

    def _fetch(self, camera_id: str, url: str) -> Optional[bytes]:
        try:
            with urllib.request.urlopen(url, timeout=self.timeout_s) as response:
                jpeg: bytes = response.read(MAX_JPEG_BYTES + 1)
        except (urllib.error.URLError, OSError) as exc:
            logger.debug("[%s] pas d'image clé sur %s (%s)", camera_id, url, exc)
            return None
        if jpeg.startswith(JPEG_MAGIC) and len(jpeg) <= MAX_JPEG_BYTES:
            return jpeg
        return None


def camera_addresses(value: str) -> list[str]:
    """ "http://a/s.jpg|http://b/s.jpg" -> ["http://a/s.jpg", "http://b/s.jpg"]"""
    urls = (url.strip() for url in value.split(URL_SEPARATOR))
    return list(dict.fromkeys(url for url in urls if url))  # sans doublon, dans l'ordre


def parse_snapshot_urls(value: str) -> dict[str, str]:
    """ "cam-01=http://h:8101/snapshot.jpg,cam-02=..." -> {"cam-01": "...", ...}"""
    urls: dict[str, str] = {}
    for entry in value.split(","):
        camera_id, _, url = entry.strip().partition("=")
        if camera_id and url:
            urls[camera_id.strip()] = url.strip()
    return urls
