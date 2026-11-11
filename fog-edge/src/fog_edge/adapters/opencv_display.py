"""Affichage d'une caméra avec ses pistes : fenêtre OpenCV, et dessin partagé avec le flux MJPEG."""

import logging
from pathlib import Path
from typing import Any, Optional, Sequence

import cv2  # dépendance obligatoire de fog-edge (pyproject.toml)
import numpy as np
import yaml

from fog_edge.domain.detection import Frame, Track
from fog_edge.domain.ports import FrameDisplay

logger = logging.getLogger(__name__)

# Couleurs BGR par classe.
COLORS: dict[str, tuple[int, int, int]] = {
    "person": (0, 200, 0),
    "car": (255, 140, 0),
    "truck": (200, 0, 200),
    "motorcycle": (0, 200, 255),
    "bus": (0, 80, 255),
}
QUIT_KEYS = {ord("q"), 27}  # q ou Échap


Polygon = list[tuple[int, int]]


def load_restricted_polygons(zones_file: Optional[str]) -> list[Polygon]:
    """Zones interdites d'un fichier <camera_id>.zones.yaml, en pixels de l'image."""
    if not zones_file or not Path(zones_file).is_file():
        return []
    try:
        data = yaml.safe_load(Path(zones_file).read_text(encoding="utf-8")) or {}
        return [
            [(int(p[0]), int(p[1])) for p in zone["polygon"]]
            for zone in data.get("zones", [])
            if zone.get("kind") == "restricted"
        ]
    except (OSError, yaml.YAMLError, KeyError, TypeError, ValueError) as exc:
        logger.warning("Zones illisibles dans %s : %s", zones_file, exc)
        return []


def annotate(
    image: Any,
    tracks: Sequence[Track],
    title: str,
    fps: float,
    zones: Sequence[Polygon] = (),
) -> Any:
    """Copy of the image with the restricted zones (red), every track box, its id,
    class and confidence, plus a title."""
    out = image.copy()
    if zones:
        overlay = out.copy()
        for polygon in zones:
            cv2.fillPoly(overlay, [np.array(polygon, dtype=np.int32)], (0, 0, 200))
        out = cv2.addWeighted(overlay, 0.25, out, 0.75, 0)
        for polygon in zones:
            cv2.polylines(
                out, [np.array(polygon, dtype=np.int32)], True, (0, 0, 255), 2
            )
    for track in tracks:
        color = COLORS.get(track.label, (255, 255, 255))
        x1, y1, x2, y2 = (int(v) for v in track.bbox.to_list())
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 2)
        cv2.putText(
            out,
            f"#{track.track_id} {track.label} {track.confidence:.2f}",
            (x1, max(15, y1 - 6)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            2,
        )
    cv2.putText(
        out,
        f"{title} | {fps:.1f} i/s | {len(tracks)} pistes",
        (10, 25),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.6,
        (255, 255, 255),
        2,
    )
    return out


class OpenCVDisplay:
    """Draws tracks and shows the frame. Disables itself if no GUI is available
    (opencv-python-headless, Docker, SSH) instead of stopping the camera."""

    def __init__(self, window_name: str, zones: Sequence[Polygon] = ()) -> None:
        self.window_name = window_name
        self.zones = list(zones)
        self.enabled = True

    def show(self, frame: Frame, tracks: Sequence[Track], fps: float) -> bool:
        """Returns False when the user asks to stop this camera (q or Esc)."""
        if not self.enabled or frame.image is None:
            return True
        image = annotate(
            frame.image, tracks, f"{self.window_name} | q = quitter", fps, self.zones
        )
        try:
            cv2.imshow(self.window_name, image)
            key = cv2.waitKey(1) & 0xFF
        except cv2.error as exc:
            logger.warning(
                "Affichage impossible (%s). Installez opencv-python (pas -headless) pour voir "
                "les vidéos. La caméra continue sans fenêtre.",
                str(exc).splitlines()[0],
            )
            self.enabled = False
            return True
        return key not in QUIT_KEYS

    def close(self) -> None:
        if self.enabled:
            try:
                cv2.destroyWindow(self.window_name)
                cv2.waitKey(1)
            except cv2.error:
                pass


class MultiDisplay:
    """Several displays at once (window + stream). Stops if any of them asks to stop."""

    def __init__(self, displays: Sequence[FrameDisplay]) -> None:
        self.displays = list(displays)

    def show(self, frame: Frame, tracks: Sequence[Track], fps: float) -> bool:
        results = [display.show(frame, tracks, fps) for display in self.displays]
        return all(results)

    def close(self) -> None:
        for display in self.displays:
            display.close()
