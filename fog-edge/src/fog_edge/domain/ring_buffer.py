"""Circular in-memory ring buffer holding compressed frames (pure Python)."""

from collections import deque
from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class BufferedFrame:
    """Compressed video frame kept in the rolling circular buffer."""

    timestamp: datetime
    jpeg_bytes: bytes
    frame_index: int

    @property
    def size_bytes(self) -> int:
        return len(self.jpeg_bytes)


class RingBuffer:
    """Rolling in-memory buffer storing compressed JPEG frames for event replay and clip export.

    Memory usage is strictly bounded by storing compressed JPEGs rather than raw RGB arrays
    (typically ~40-60 KB per frame instead of ~6 MB uncompressed at 1080p).
    """

    def __init__(self, max_seconds: float = 10.0, max_frames: int = 150) -> None:
        self.max_seconds = max_seconds
        self.max_frames = max_frames
        self._buffer: deque[BufferedFrame] = deque()

    def push(
        self, timestamp: datetime, jpeg_bytes: bytes, frame_index: int = 0
    ) -> None:
        """Pushes a new compressed frame and purges expired frames."""
        frame = BufferedFrame(
            timestamp=timestamp, jpeg_bytes=jpeg_bytes, frame_index=frame_index
        )
        self._buffer.append(frame)

        # Evict by count
        while len(self._buffer) > self.max_frames:
            self._buffer.popleft()

        # Evict by time horizon
        now = timestamp
        while len(self._buffer) > 1:
            oldest = self._buffer[0]
            age = (now - oldest.timestamp).total_seconds()
            if age > self.max_seconds:
                self._buffer.popleft()
            else:
                break

    def get_frames_in_range(
        self, start: datetime, end: datetime
    ) -> list[BufferedFrame]:
        """Returns all buffered frames whose timestamp falls within [start, end]."""
        return [f for f in self._buffer if start <= f.timestamp <= end]

    def get_last_n_seconds(
        self, n: float, now: Optional[datetime] = None
    ) -> list[BufferedFrame]:
        """Returns frames recorded in the last n seconds."""
        if not self._buffer:
            return []
        ref_time = now if now is not None else self._buffer[-1].timestamp
        return [
            f for f in self._buffer if (ref_time - f.timestamp).total_seconds() <= n
        ]

    def get_all_frames(self) -> list[BufferedFrame]:
        """Returns all currently buffered frames."""
        return list(self._buffer)

    def clear(self) -> None:
        self._buffer.clear()

    @property
    def count(self) -> int:
        return len(self._buffer)

    @property
    def duration_seconds(self) -> float:
        if len(self._buffer) < 2:
            return 0.0
        return (self._buffer[-1].timestamp - self._buffer[0].timestamp).total_seconds()

    @property
    def size_bytes(self) -> int:
        return sum(f.size_bytes for f in self._buffer)
