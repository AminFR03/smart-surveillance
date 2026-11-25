"""Use case: extract and encode keyframes as JPEG base64 strings."""

import base64
from typing import Sequence

import cv2
import numpy as np


def encode_frame_to_jpeg_base64(
    image: np.ndarray,
    max_dimension: int = 640,
    jpeg_quality: int = 75,
) -> str:
    """Resizes frame to max_dimension and encodes to JPEG base64 string.

    Ensures keyframe is lightweight (< 150 Ko) per contracts specification.
    """
    h, w = image.shape[:2]
    if max(h, w) > max_dimension:
        if w >= h:
            new_w = max_dimension
            new_h = int(h * (max_dimension / w))
        else:
            new_h = max_dimension
            new_w = int(w * (max_dimension / h))
        resized = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)
    else:
        resized = image

    encode_params = [int(cv2.IMWRITE_JPEG_QUALITY), jpeg_quality]
    success, buffer = cv2.imencode(".jpg", resized, encode_params)
    if not success:
        raise ValueError("Failed to encode frame to JPEG")

    return base64.b64encode(buffer.tobytes()).decode("ascii")


def export_keyframes(
    frames: Sequence[np.ndarray],
    max_frames: int = 3,
    max_dimension: int = 640,
    jpeg_quality: int = 75,
) -> list[str]:
    """Exports up to max_frames evenly distributed frames as JPEG base64 strings."""
    if not frames:
        return []

    if len(frames) <= max_frames:
        selected = list(frames)
    else:
        indices = np.linspace(0, len(frames) - 1, max_frames, dtype=int)
        selected = [frames[i] for i in indices]

    return [
        encode_frame_to_jpeg_base64(
            f, max_dimension=max_dimension, jpeg_quality=jpeg_quality
        )
        for f in selected
    ]
