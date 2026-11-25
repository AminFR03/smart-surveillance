"""Use case for exporting an MP4 video clip upon receiving a clip-request from fog-hub."""

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional

from fog_edge.domain.ports import ClipExporter
from fog_edge.domain.ring_buffer import RingBuffer


@dataclass
class ExportClipUseCase:
    """Exports MP4 evidence video clips from ring buffer."""

    ring_buffer: RingBuffer
    clip_exporter: ClipExporter
    output_dir: str = "/data/clips"

    def execute(
        self,
        request_id: str,
        event_id: str,
        from_ts: datetime,
        to_ts: datetime,
    ) -> Optional[str]:
        """Gathers buffered frames in the requested time interval and exports MP4 clip."""
        # 1. Fetch frames from rolling ring buffer
        frames = self.ring_buffer.get_frames_in_range(from_ts, to_ts)
        if not frames:
            # Fallback: take latest available frames if exact window shifted
            frames = self.ring_buffer.get_all_frames()
            if not frames:
                return None

        # 2. Prepare output path
        Path(self.output_dir).mkdir(parents=True, exist_ok=True)
        filename = f"clip_{event_id}_{request_id}.mp4"
        out_path = os.path.join(self.output_dir, filename)

        # 3. Export video via adapter
        exported_path = self.clip_exporter.export(frames, out_path)
        return exported_path
