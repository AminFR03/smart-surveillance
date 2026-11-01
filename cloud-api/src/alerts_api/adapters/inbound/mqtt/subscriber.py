"""Abonné MQTT : côté « réception » du contrat contracts/mqtt-topics.md."""

import logging
import socket
from enum import Enum
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from pydantic import ValidationError

from alerts_api.adapters.inbound.alert_event import AlertEventIn, ingest_event
from alerts_api.application.ingest_alert import IngestOutcome
from alerts_api.config import Settings
from alerts_api.container import Services
from alerts_api.domain.errors import InvalidAlert

logger = logging.getLogger(__name__)
SOURCE = "mqtt"


class MessageOutcome(Enum):
    STORED = "stored"
    DUPLICATE = "duplicate"
    REJECTED = "rejected"  # message invalide : acquitté puis ignoré, il ne reviendra pas
    FAILED = "failed"  # panne d'infrastructure : non acquitté, le courtier le relivrera


class AlertMessageHandler:
    """Transforme un message MQTT en appel à ingest_alert, sans jamais lever d'exception."""

    def __init__(self, services: Services) -> None:
        self._services = services

    def handle(self, topic: str, payload: bytes) -> MessageOutcome:
        try:
            event = AlertEventIn.model_validate_json(payload)
            _check_topic_matches(topic, event)
            result = ingest_event(event, self._services.ingest, self._services.metrics, SOURCE)
        except (ValidationError, InvalidAlert, TopicMismatch) as exc:
            self._services.metrics.record_rejection(SOURCE)
            logger.warning("rejected alert on %s: %s", topic, _short(exc))
            return MessageOutcome.REJECTED
        except Exception:
            logger.exception("could not ingest alert on %s, leaving it unacknowledged", topic)
            return MessageOutcome.FAILED

        if result.outcome is IngestOutcome.DUPLICATE:
            logger.info("duplicate alert %s ignored", result.event_id)
            return MessageOutcome.DUPLICATE
        logger.info("alert %s stored", result.event_id)
        return MessageOutcome.STORED


class TopicMismatch(ValueError):
    pass


def _check_topic_matches(topic: str, event: AlertEventIn) -> None:
    expected = f"surveillance/{event.site}/{event.camera_id}/alerts"
    if topic != expected:
        raise TopicMismatch(f"topic {topic!r} does not match payload ({expected!r})")


def _short(exc: Exception) -> str:
    text = str(exc).replace("\n", " ")
    return text if len(text) <= 300 else text[:300] + "…"


class MqttAlertSubscriber:
    """Connexion paho-mqtt : QoS 1, session persistante, reconnexion automatique."""

    def __init__(self, settings: Settings, handler: AlertMessageHandler) -> None:
        self._settings = settings
        self._handler = handler
        client_id = settings.mqtt_client_id or f"alerts-api-{socket.gethostname()}"
        self._client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id=client_id,
            clean_session=False,
            manual_ack=True,
        )
        if settings.mqtt_username:
            self._client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
        self._client.reconnect_delay_set(min_delay=1, max_delay=30)
        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_message = self._on_message

    def start(self) -> None:
        logger.info("connecting to MQTT %s:%s", self._settings.mqtt_host, self._settings.mqtt_port)
        self._client.connect_async(self._settings.mqtt_host, self._settings.mqtt_port, keepalive=30)
        self._client.loop_start()

    def stop(self) -> None:
        self._client.disconnect()
        self._client.loop_stop()

    def _on_connect(
        self, client: mqtt.Client, _userdata: Any, _flags: Any, reason_code: Any, _props: Any
    ) -> None:
        if reason_code.is_failure:
            logger.error("MQTT connection refused: %s", reason_code)
            return
        client.subscribe(self._settings.mqtt_topic, qos=1)
        logger.info("subscribed to %s", self._settings.mqtt_topic)

    def _on_disconnect(
        self, _client: mqtt.Client, _userdata: Any, _flags: Any, reason_code: Any, _props: Any
    ) -> None:
        logger.warning("MQTT disconnected (%s), paho will reconnect", reason_code)

    def _on_message(self, client: mqtt.Client, _userdata: Any, message: mqtt.MQTTMessage) -> None:
        outcome = self._handler.handle(message.topic, message.payload)
        if outcome is not MessageOutcome.FAILED:
            client.ack(message.mid, message.qos)
