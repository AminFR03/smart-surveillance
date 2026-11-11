"""Application use case: build and publish a confirmed alert."""

from typing import Any

from fog_hub.domain.ports import AlertPublisher, OutboxStorage


def raise_alert(
    alert: dict[str, Any],
    publisher: AlertPublisher,
    outbox: OutboxStorage,
    topic: str = "surveillance/{site}/hub/alerts",
) -> None:
    """Publishes alert to cloud broker, falls back to outbox on failure.

    Args:
        alert: Alert dict conforming to alert-event.schema.json v2.
        publisher: MQTT publisher targeting the cloud broker.
        outbox: SQLite outbox for offline resilience.
        topic: MQTT topic pattern (site replaced from alert).
    """
    resolved_topic = topic.format(site=alert.get("site", "unknown"))

    if publisher.is_connected():
        try:
            publisher.publish_alert(alert)
            return
        except Exception:
            pass

    # Broker unreachable: persist to outbox for later replay
    outbox.save(topic=resolved_topic, payload=alert, qos=1)

