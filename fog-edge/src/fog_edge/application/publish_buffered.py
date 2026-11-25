"""Use case for flushing offline buffered candidate events upon MQTT reconnection."""

import json
from dataclasses import dataclass

from fog_edge.domain.ports import CandidatePublisher, MetricsCollector, OutboxStorage


@dataclass
class PublishBufferedUseCase:
    """Replays queued QoS 1 candidate messages stored in SQLite outbox."""

    outbox: OutboxStorage
    candidate_publisher: CandidatePublisher
    metrics: MetricsCollector

    def execute(self, max_batch: int = 100) -> int:
        """Retrieves and publishes pending messages in FIFO order.

        Returns count of successfully flushed messages.
        """
        pending = self.outbox.get_pending(limit=max_batch)
        sent_count = 0

        for msg in pending:
            try:
                # msg contains (id, topic, payload, created_at, qos)
                payload_dict = (
                    json.loads(msg.payload)
                    if isinstance(msg.payload, str)
                    else msg.payload
                )
                self.candidate_publisher.publish_candidate(payload_dict)
                self.outbox.mark_sent(msg.id)
                sent_count += 1
            except Exception:
                # Stop batch if publishing fails again
                break

        # Update gauge metric
        remaining = self.outbox.count_pending()
        self.metrics.set_outbox_size(remaining)

        return sent_count
