"""MQTT publisher adapter with automatic reconnection, last-will, and offline outbox."""

import json
import logging
import threading
from datetime import datetime, timezone
from typing import Any, Callable, Optional, Sequence

import paho.mqtt.client as mqtt  # dépendance obligatoire (pyproject.toml)
from paho.mqtt.enums import CallbackAPIVersion

from fog_edge.domain.candidate_event import CandidateEvent
from fog_edge.domain.detection import Track

logger = logging.getLogger(__name__)


class MqttPublisher:
    """MQTT publishing adapter interfacing fog-edge with the local broker on fog-hub."""

    def __init__(
        self,
        host: str,
        port: int,
        site: str,
        camera_id: str,
        fog_node: str,
        outbox_storage: Optional[Any] = None,
        on_clip_request_cb: Optional[Callable[[dict[str, Any]], None]] = None,
    ) -> None:
        self.host = host
        self.port = port
        self.site = site
        self.camera_id = camera_id
        self.fog_node = fog_node
        self.outbox = outbox_storage
        self.on_clip_request_cb = on_clip_request_cb

        # Topic definitions
        self.tracks_topic = f"surveillance/{site}/{camera_id}/tracks"
        self.candidates_topic = f"surveillance/{site}/{camera_id}/candidates"
        self.status_topic = f"surveillance/{site}/{fog_node}/status"
        self.clip_request_topic = f"surveillance/{site}/{camera_id}/clip-request"

        self._connected = False
        self._connected_event = threading.Event()
        self._fps_estimate = 5.0

        # Initialize paho client (v2 API)
        client_id = f"fog-edge-{camera_id}-{fog_node}"
        try:
            self.client = mqtt.Client(CallbackAPIVersion.VERSION2, client_id=client_id)
        except Exception:
            self.client = mqtt.Client(client_id=client_id)

        self._setup_client()

    def _setup_client(self) -> None:
        # Configure Last Will Testament (retained offline state)
        last_will_payload = json.dumps(
            {
                "state": "offline",
                "camera_id": self.camera_id,
                "fog_node": self.fog_node,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        self.client.will_set(
            topic=self.status_topic,
            payload=last_will_payload,
            qos=1,
            retain=True,
        )

        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_message

        # Reconnect parameters (exponential backoff)
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

    def connect(self) -> None:
        """Connects to the broker and starts the background network loop."""
        try:
            logger.info("Connexion au courtier MQTT %s:%d ...", self.host, self.port)
            self.client.connect_async(self.host, self.port, keepalive=60)
            self.client.loop_start()
        except Exception as e:
            logger.warning(
                "Échec initial de connexion MQTT : %s (tentative en arrière-plan)", e
            )

    def disconnect(self) -> None:
        """Gracefully disconnects from broker after publishing offline state."""
        try:
            offline_payload = json.dumps(
                {
                    "state": "offline",
                    "camera_id": self.camera_id,
                    "fog_node": self.fog_node,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
            self.client.publish(self.status_topic, offline_payload, qos=1, retain=True)
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            pass

    def _on_connect(
        self, client: Any, userdata: Any, flags: Any, rc: Any, properties: Any = None
    ) -> None:
        if rc == 0 or getattr(rc, "is_failure", False) is False:
            self._connected = True
            self._connected_event.set()
            logger.info("Connecté au broker MQTT avec succès (%s)", self.status_topic)

            # Publish retained online status
            online_payload = json.dumps(
                {
                    "state": "online",
                    "camera_id": self.camera_id,
                    "fog_node": self.fog_node,
                    "fps": self._fps_estimate,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            )
            self.client.publish(self.status_topic, online_payload, qos=1, retain=True)

            # Subscribe to clip requests
            self.client.subscribe(self.clip_request_topic, qos=1)
            logger.info("Abonné à : %s", self.clip_request_topic)
        else:
            self._connected = False
            logger.error("Connexion MQTT rejetée, code retour : %s", rc)

    def _on_disconnect(
        self,
        client: Any,
        userdata: Any,
        flags: Any,
        rc: Any = 0,
        properties: Any = None,
    ) -> None:
        self._connected = False
        self._connected_event.clear()
        logger.warning("Déconnecté du broker MQTT (rc=%s). Mode hors ligne activé.", rc)

    def _on_message(self, client: Any, userdata: Any, msg: Any) -> None:
        logger.info("Message MQTT reçu sur %s", msg.topic)
        if msg.topic == self.clip_request_topic and self.on_clip_request_cb:
            try:
                data = json.loads(msg.payload.decode("utf-8"))
                self.on_clip_request_cb(data)
            except Exception as e:
                logger.error("Erreur de décodage de clip-request : %s", e)

    def publish_tracks(
        self,
        camera_id: str,
        frame_ts: datetime,
        tracks: Sequence[Track],
        lost_ids_hint: Optional[list[int]] = None,
    ) -> None:
        """Publishes continuous stream of tracks (QoS 0). Never blocks."""
        if not self._connected:
            return

        ts_str = frame_ts.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
        payload = {
            "schema_version": 1,
            "camera_id": camera_id,
            "frame_ts": ts_str,
            "tracks": [t.to_dict() for t in tracks],
        }
        if lost_ids_hint:
            payload["lost_ids_hint"] = lost_ids_hint

        payload_bytes = json.dumps(payload).encode("utf-8")
        self.client.publish(self.tracks_topic, payload_bytes, qos=0)

    def publish_candidate(self, event: CandidateEvent | dict[str, Any]) -> None:
        """Publishes a suspicious candidate event (QoS 1).

        Buffers in SQLite outbox if broker is offline or send fails.
        """
        payload_dict = event.to_dict() if isinstance(event, CandidateEvent) else event
        payload_bytes = json.dumps(payload_dict).encode("utf-8")

        if self._connected:
            info = self.client.publish(self.candidates_topic, payload_bytes, qos=1)
            # If not published immediately or disconnected
            if not info.is_published() and not self._connected:
                if self.outbox:
                    self.outbox.save(self.candidates_topic, payload_dict, qos=1)
        else:
            if self.outbox:
                logger.info(
                    "Broker injoignable : enregistrement du candidat dans l'outbox SQLite"
                )
                self.outbox.save(self.candidates_topic, payload_dict, qos=1)

    @property
    def is_connected(self) -> bool:
        return self._connected

    def wait_until_connected(self, timeout_s: float) -> bool:
        """Waits for the first connection; False if the broker is still unreachable."""
        return self._connected_event.wait(timeout_s)

    def set_fps_estimate(self, fps: float) -> None:
        self._fps_estimate = round(fps, 1)
