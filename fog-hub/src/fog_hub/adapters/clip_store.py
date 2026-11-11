"""Local filesystem storage adapter for MP4 alert evidence clips."""

import os
from pathlib import Path


class LocalClipStore:
    """Manages MP4 clip files stored on local disk prior to cloud upload."""

    def __init__(self, storage_dir: str = "data/clips") -> None:
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)

    def save_clip(self, event_id: str, data: bytes) -> str:
        """Saves MP4 binary data to disk with event_id as filename."""
        clip_path = self.storage_dir / f"{event_id}.mp4"
        with open(clip_path, "wb") as f:
            f.write(data)
        return str(clip_path)

    def get_clip_path(self, event_id: str) -> str | None:
        """Returns file path if clip exists, None otherwise."""
        clip_path = self.storage_dir / f"{event_id}.mp4"
        return str(clip_path) if clip_path.is_file() else None

    def delete_clip(self, event_id: str) -> bool:
        """Removes local clip after confirmed cloud upload."""
        clip_path = self.storage_dir / f"{event_id}.mp4"
        if clip_path.is_file():
            os.remove(clip_path)
            return True
        return False

