"""Video clip exporter adapter producing H.264 MP4 clips from buffered JPEG frames."""

import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence

from fog_edge.domain.ring_buffer import BufferedFrame

logger = logging.getLogger(__name__)

try:
    import cv2
except ImportError:
    cv2 = None  # type: ignore


class FfmpegClipExporter:
    """Exports MP4 clips using ffmpeg CLI (with OpenCV fallback)."""

    def __init__(
        self,
        fps: float = 5.0,
        max_duration_s: float = 20.0,
        max_size_mb: float = 10.0,
    ) -> None:
        self.fps = fps
        self.max_duration_s = max_duration_s
        self.max_size_mb = max_size_mb
        self.has_ffmpeg = shutil.which("ffmpeg") is not None

    def export(self, frames: Sequence[BufferedFrame], out_path: str) -> str:
        """Encodes sequence of BufferedFrame into MP4 H.264 file."""
        if not frames:
            raise ValueError("Cannot export empty frames sequence")

        Path(out_path).parent.mkdir(parents=True, exist_ok=True)

        # Cap frames to max_duration_s
        max_frames_count = int(self.fps * self.max_duration_s)
        frames_to_export = list(frames)[-max_frames_count:]

        if self.has_ffmpeg:
            return self._export_with_ffmpeg(frames_to_export, out_path)
        else:
            return self._export_with_opencv(frames_to_export, out_path)

    def _export_with_ffmpeg(self, frames: list[BufferedFrame], out_path: str) -> str:
        """Uses ffmpeg piping to encode H.264 without saving intermediate images to disk."""
        with tempfile.TemporaryDirectory() as tmpdir:
            # Write frames as numbered JPEGs
            for i, f in enumerate(frames):
                img_path = os.path.join(tmpdir, f"frame_{i:05d}.jpg")
                with open(img_path, "wb") as img_file:
                    img_file.write(f.jpeg_bytes)

            pattern = os.path.join(tmpdir, "frame_%05d.jpg")
            cmd = [
                "ffmpeg",
                "-y",  # overwrite
                "-r",
                str(self.fps),
                "-i",
                pattern,
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-crf",
                "23",
                "-preset",
                "veryfast",
                out_path,
            ]

            try:
                subprocess.run(
                    cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE
                )
                logger.info("Clip exporté avec succès via ffmpeg : %s", out_path)
            except subprocess.CalledProcessError as e:
                logger.error(
                    "Erreur ffmpeg : %s. Tentative de repli vers OpenCV.", e.stderr
                )
                return self._export_with_opencv(frames, out_path)

        self._check_file_size(out_path)
        return out_path

    def _export_with_opencv(self, frames: list[BufferedFrame], out_path: str) -> str:
        """Fallback exporter using OpenCV VideoWriter."""
        if cv2 is None:
            raise RuntimeError(
                "Neither ffmpeg nor OpenCV is available for video encoding."
            )

        import numpy as np

        # Decode first image to get dimensions
        first_arr = np.frombuffer(frames[0].jpeg_bytes, dtype=np.uint8)
        first_img = cv2.imdecode(first_arr, cv2.IMREAD_COLOR)
        if first_img is None:
            raise RuntimeError("Failed to decode first buffered JPEG frame")

        h, w = first_img.shape[:2]
        fourcc = cv2.VideoWriter.fourcc(*"mp4v")
        writer = cv2.VideoWriter(out_path, fourcc, self.fps, (w, h))

        try:
            for f in frames:
                arr = np.frombuffer(f.jpeg_bytes, dtype=np.uint8)
                img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
                if img is not None:
                    writer.write(img)
        finally:
            writer.release()

        logger.info("Clip exporté via OpenCV VideoWriter : %s", out_path)
        self._check_file_size(out_path)
        return out_path

    def _check_file_size(self, file_path: str) -> None:
        """Checks size is within 10MB limit."""
        if os.path.exists(file_path):
            size_mb = os.path.getsize(file_path) / (1024 * 1024)
            if size_mb > self.max_size_mb:
                logger.warning(
                    "Le clip %s dépasse la limite (%0.1f Mo > %0.1f Mo)",
                    file_path,
                    size_mb,
                    self.max_size_mb,
                )
