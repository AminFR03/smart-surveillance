"""MQTT publisher adapter sending alerts to cloud broker (QoS 1)."""

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)

try:
    import paho.mqtt.client as mqtt
    from paho.mqtt.enums import CallbackAPIVersion  # type: ignore[attr-defined]
    _PAHO_V2 = True
except ImportError:
    _PAHO_V2 = False


class MQTTCloudPublisher:
    """Publishes validated alerts to the cloud broker over MQTT (QoS 1)."""

    def __init__(
        self,
        host: str = "localhost",
        port: int = 1883,
        client_id: str = "fog-hub-cloud-publisher",
    ) -> None:
        self.host = host
        self.port = port
        self.client_id = client_id
        self._connected = False

        if _PAHO_V2:
            self._client = mqtt.Client(CallbackAPIVersion.VERSION2, client_id=self.client_id)
        else:
            self._client = mqtt.Client(client_id=self.client_id)  # type: ignore[call-arg]

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect

    def connect(self) -> None:
        try:
            self._client.connect_async(self.host, self.port, keepalive=60)
            self._client.loop_start()
        except Exception as e:
            logger.warning("Échec de connexion au courtier MQTT cloud (%s:%d): %s", self.host, self.port, e)
            self._connected = False

    def disconnect(self) -> None:
        self._client.loop_stop()
        self._client.disconnect()
        self._connected = False

    def is_connected(self) -> bool:
        return self._connected

    def publish_alert(self, alert: dict[str, Any], topic: str | None = None) -> None:
        """Publishes alert JSON payload with QoS 1."""
        site = alert.get("site", "default")
        resolved_topic = topic or f"surveillance/{site}/hub/alerts"
        payload = json.dumps(alert).encode("utf-8")

        info = self._client.publish(resolved_topic, payload, qos=1)
        if info.rc != mqtt.MQTT_ERR_SUCCESS and not self._connected:
            raise ConnectionError(f"MQTT publish failed with code {info.rc}")

    def _on_connect(self, client: Any, userdata: Any, flags: Any, rc: Any, *args: Any) -> None:
        self._connected = True
        logger.info("Connecté au courtier MQTT cloud (%s:%d)", self.host, self.port)

    def _on_disconnect(self, client: Any, userdata: Any, *args: Any) -> None:
        self._connected = False
        logger.warning("Déconnecté du courtier MQTT cloud")

