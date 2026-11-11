"""Application use case: flush pending outbox messages to cloud publisher."""

from typing import Any

from fog_hub.domain.ports import AlertPublisher, OutboxStorage


def flush_outbox(publisher: AlertPublisher, outbox: OutboxStorage, batch_size: int = 50) -> int:
    """Attempts to send stored alerts in FIFO order when broker is reachable.

    Returns the number of messages successfully sent.
    """
    if not publisher.is_connected():
        return 0

    pending = outbox.get_pending(limit=batch_size)
    sent = 0

    for msg in pending:
        try:
            publisher.publish_alert(msg.payload)
            outbox.mark_sent(msg.id)
            sent += 1
        except Exception:
            break  # Stop on first failure; retry later

    return sent

