"""Adaptateurs en mémoire : tests unitaires et lancement local sans PostgreSQL ni MinIO."""

from datetime import datetime
from threading import Lock
from uuid import UUID

from alerts_api.domain.alert import Alert
from alerts_api.domain.ports import AlertPage, AlertQuery


class InMemoryAlertRepository:
    def __init__(self) -> None:
        self._alerts: dict[UUID, Alert] = {}
        self._lock = Lock()

    def add(self, alert: Alert) -> bool:
        with self._lock:
            if alert.event_id in self._alerts:
                return False
            self._alerts[alert.event_id] = alert
            return True

    def exists(self, event_id: UUID) -> bool:
        return event_id in self._alerts

    def get(self, event_id: UUID) -> Alert | None:
        return self._alerts.get(event_id)

    def search(self, query: AlertQuery) -> AlertPage:
        matching = [alert for alert in self._alerts.values() if _matches(alert, query)]
        matching.sort(key=lambda alert: (alert.detected_at, str(alert.event_id)), reverse=True)
        return AlertPage(
            items=matching[query.offset : query.offset + query.limit],
            total=len(matching),
        )


def _matches(alert: Alert, query: AlertQuery) -> bool:
    return (
        _equals_if_set(alert.site, query.site)
        and (query.camera_id is None or query.camera_id in alert.cameras)
        and _equals_if_set(alert.event_type, query.event_type)
        and _equals_if_set(alert.severity, query.severity)
        and _equals_if_set(alert.zone, query.zone)
        and (query.min_score is None or alert.score >= query.min_score)
        and _within(alert.detected_at, query.detected_from, query.detected_to)
    )


def _equals_if_set(value: str | None, expected: str | None) -> bool:
    return expected is None or value == expected


def _within(value: datetime, start: datetime | None, end: datetime | None) -> bool:
    return (start is None or value >= start) and (end is None or value <= end)


class InMemoryPhotoStorage:
    def __init__(self) -> None:
        self._photos: dict[str, bytes] = {}

    def save(self, key: str, photo: bytes) -> None:
        self._photos[key] = photo

    def load(self, key: str) -> bytes:
        return self._photos[key]

    def temporary_url(self, key: str) -> str | None:
        return None

    def __contains__(self, key: object) -> bool:
        return key in self._photos
