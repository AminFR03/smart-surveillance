"""Tests unitaires pour flush_outbox (mocks en mémoire)."""

from dataclasses import dataclass
from typing import Any

from fog_hub.application.flush_outbox import flush_outbox
from fog_hub.adapters.sqlite_outbox import OutboxMessage


@dataclass
class FakeMessage:
    id: int
    topic: str
    payload: dict[str, Any]
    qos: int = 1
    created_at: str = "2026-11-20T12:00:00Z"


class FakePublisher:
    def __init__(self, connected: bool = True) -> None:
        self._connected = connected
        self.published: list[Any] = []

    def publish_alert(self, alert: dict[str, Any]) -> None:
        self.published.append(alert)

    def is_connected(self) -> bool:
        return self._connected


class FakeOutbox:
    def __init__(self, messages: list[FakeMessage]) -> None:
        self._messages = list(messages)
        self._deleted: list[int] = []

    def save(self, topic: str, payload: Any, qos: int = 1) -> int:
        return 0

    def get_pending(self, limit: int = 100) -> list[FakeMessage]:
        return self._messages[:limit]

    def mark_sent(self, message_id: int) -> None:
        self._deleted.append(message_id)
        self._messages = [m for m in self._messages if m.id != message_id]

    def count_pending(self) -> int:
        return len(self._messages)


def test_flush_sends_all_when_connected():
    messages = [
        FakeMessage(id=1, topic="t", payload={"event_id": "a"}),
        FakeMessage(id=2, topic="t", payload={"event_id": "b"}),
    ]
    publisher = FakePublisher(connected=True)
    outbox = FakeOutbox(messages)

    sent = flush_outbox(publisher, outbox)  # type: ignore[arg-type]
    assert sent == 2
    assert outbox.count_pending() == 0


def test_flush_does_nothing_when_disconnected():
    messages = [FakeMessage(id=1, topic="t", payload={})]
    publisher = FakePublisher(connected=False)
    outbox = FakeOutbox(messages)

    sent = flush_outbox(publisher, outbox)  # type: ignore[arg-type]
    assert sent == 0
    assert outbox.count_pending() == 1

