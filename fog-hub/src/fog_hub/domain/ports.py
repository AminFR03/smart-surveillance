"""Ports (interfaces) for the fog-hub hexagonal architecture."""

from datetime import datetime
from typing import Any, Protocol


class TrackEventSubscriber(Protocol):
    """Subscribes to track events from edge nodes via MQTT."""

    def start(self) -> None: ...
    def stop(self) -> None: ...


class AlertPublisher(Protocol):
    """Publishes alert events to the cloud broker via MQTT."""

    def publish_alert(self, alert: dict[str, Any]) -> None: ...
    def is_connected(self) -> bool: ...


class ClipRequester(Protocol):
    """Sends clip-request commands to edge nodes via MQTT."""

    def request_clip(
        self, site: str, camera_id: str, event_id: str, detected_at: datetime
    ) -> None: ...


class OutboxStorage(Protocol):
    """Persistent ordered storage for alerts when cloud is unreachable."""

    def save(self, topic: str, payload: dict[str, Any], qos: int = 1) -> int: ...
    def get_pending(self, limit: int = 100) -> list[Any]: ...
    def mark_sent(self, message_id: int) -> None: ...
    def count_pending(self) -> int: ...


class ClipStore(Protocol):
    """Local storage for MP4 clips before cloud upload."""

    def save_clip(self, event_id: str, data: bytes) -> str: ...
    def get_clip_path(self, event_id: str) -> str | None: ...


class LocalSiren(Protocol):
    """Triggers local parking alarm (console, GPIO, or display)."""

    def activate(self, reason: str, severity: str) -> None: ...
    def deactivate(self) -> None: ...
