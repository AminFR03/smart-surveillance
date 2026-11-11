"""Adaptateur adaptateur MQTT subscriber pour le fog-hub."""

import json
import logging
import threading
from typing import Any, Callable

logger = logging.getLogger(__name__)

try:
    import paho.mqtt.client as mqtt
    from paho.mqtt.enums import CallbackAPIVersion  # type: ignore[attr-defined]
    _PAHO_V2 = True
except ImportError:
    _PAHO_V2 = False


class MQTTSubscriber:
    """Subscribe to track and candidate events from edge nodes via local Mosquitto.

    Topics:
    - surveillance/{site}/{camera_id}/tracks        QoS 0
    - surveillance/{site}/{camera_id}/candidates    QoS 1
    """

    def __init__(
        self,
        host: str = "localhost",
        port: int = 1883,
        site: str = "parking-nord",
        on_tracks: Callable[[str, dict[str, Any]], None] | None = None,
        on_candidate: Callable[[str, dict[str, Any]], None] | None = None,
        on_clip_request_response: Callable[[str, dict[str, Any]], None] | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.site = site
        self.on_tracks = on_tracks
        self.on_candidate = on_candidate

        if _PAHO_V2:
            self._client = mqtt.Client(CallbackAPIVersion.VERSION2, client_id="fog-hub-subscriber")
        else:
            self._client = mqtt.Client(client_id="fog-hub-subscriber")  # type: ignore[call-arg]

        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self._client.will_set(
            f"surveillance/{self.site}/hub/status",
            payload="offline",
            qos=1,
            retain=True,
        )

    def start(self) -> None:
        self._client.connect_async(self.host, self.port, keepalive=60)
        self._client.loop_start()

    def stop(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()

    def _on_connect(self, client: Any, userdata: Any, flags: Any, *args: Any) -> None:
        logger.info("fog-hub abonné au courtier MQTT local (%s:%d)", self.host, self.port)
        client.subscribe(f"surveillance/{self.site}/+/tracks", qos=0)
        client.subscribe(f"surveillance/{self.site}/+/candidates", qos=1)

    def _on_message(self, client: Any, userdata: Any, msg: Any) -> None:
        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except Exception:
            logger.warning("fog-hub: message MQTT non-JSON ignoré sur %s", msg.topic)
            return

        topic = msg.topic
        if topic.endswith("/tracks") and self.on_tracks:
            self.on_tracks(topic, payload)
        elif topic.endswith("/candidates") and self.on_candidate:
            self.on_candidate(topic, payload)

