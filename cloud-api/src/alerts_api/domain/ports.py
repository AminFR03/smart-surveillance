from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from alerts_api.domain.alert import Alert


@dataclass(frozen=True)
class AlertQuery:
    """Filtres de GET /alerts ; les alertes sont triées de la plus récente à la plus ancienne."""

    site: str | None = None
    camera_id: str | None = None  # l'alerte correspond si cette caméra est dans `cameras`
    event_type: str | None = None
    severity: str | None = None
    zone: str | None = None
    min_score: int | None = None
    detected_from: datetime | None = None
    detected_to: datetime | None = None
    limit: int = 50
    offset: int = 0


@dataclass(frozen=True)
class AlertPage:
    items: list[Alert]
    total: int


class AlertRepository(Protocol):
    def add(self, alert: Alert) -> bool:
        """Enregistre l'alerte ; renvoie False si son event_id existe déjà."""
        ...

    def exists(self, event_id: UUID) -> bool: ...

    def get(self, event_id: UUID) -> Alert | None: ...

    def search(self, query: AlertQuery) -> AlertPage: ...


class PhotoStorage(Protocol):
    def save(self, key: str, photo: bytes) -> None: ...

    def load(self, key: str) -> bytes: ...

    def temporary_url(self, key: str) -> str | None:
        """Lien de courte durée vers l'image, ou None si le stockage n'en fournit pas."""
        ...


class Clock(Protocol):
    def now(self) -> datetime: ...
