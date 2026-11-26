"""Lien MQTT entre les fog-hubs : chaque hub publie son heartbeat et écoute celui des autres."""

import json
import logging
from typing import Any, Callable, Mapping

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion

from fog_hub.domain.standby import HubHeartbeat

logger = logging.getLogger(__name__)

KEEPALIVE_S = 4  # last will envoyé par le courtier environ 6 s après une panne brutale


def hub_heartbeat_topic(site: str, hub_node: str) -> str:
    return f"surveillance/{site}/{hub_node}/hub-heartbeat"


class MqttHubLink:
    def __init__(
        self,
        host: str,
        port: int,
        site: str,
        hub_node: str,
        on_heartbeat: Callable[[Mapping[str, Any]], None],
    ) -> None:
        self.host, self.port = host, port
        self.topic = hub_heartbeat_topic(site, hub_node)
        self._subscription = hub_heartbeat_topic(site, "+")
        self._on_heartbeat = on_heartbeat
        self.client = mqtt.Client(
            CallbackAPIVersion.VERSION2, client_id=f"fog-hub-link-{hub_node}"
        )
        offline = HubHeartbeat(hub_node=hub_node, online=False).to_payload()
        self.client.will_set(self.topic, json.dumps(offline), qos=1, retain=True)
        self.client.reconnect_delay_set(min_delay=1, max_delay=10)
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message

    def connect(self) -> None:
        self.client.connect_async(self.host, self.port, keepalive=KEEPALIVE_S)
        self.client.loop_start()

    def publish(self, heartbeat: HubHeartbeat) -> None:
        self.client.publish(
            self.topic, json.dumps(heartbeat.to_payload()), qos=1, retain=True
        )

    def close(self, offline: HubHeartbeat) -> None:
        try:
            info = self.client.publish(
                self.topic, json.dumps(offline.to_payload()), qos=1, retain=True
            )
            if self.client.is_connected():
                info.wait_for_publish(timeout=2.0)
        finally:
            self.client.loop_stop()
            self.client.disconnect()

    def _on_connect(
        self, client: Any, _u: Any, _f: Any, reason: Any, _p: Any = None
    ) -> None:
        if getattr(reason, "is_failure", False):
            logger.error("Connexion MQTT (hubs) refusée : %s", reason)
            return
        client.subscribe(self._subscription, qos=1)

    def _on_message(self, _c: Any, _u: Any, message: Any) -> None:
        try:
            payload = json.loads(message.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if isinstance(payload, dict):
            self._on_heartbeat(payload)
