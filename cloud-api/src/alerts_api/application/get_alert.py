from dataclasses import dataclass
from uuid import UUID

from alerts_api.domain.alert import Alert
from alerts_api.domain.errors import AlertNotFound
from alerts_api.domain.ports import AlertRepository, PhotoStorage


class GetAlert:
    def __init__(self, repository: AlertRepository) -> None:
        self._repository = repository

    def __call__(self, event_id: UUID) -> Alert:
        alert = self._repository.get(event_id)
        if alert is None:
            raise AlertNotFound(event_id)
        return alert


@dataclass(frozen=True)
class AlertPhoto:
    """Soit un lien de courte durée (MinIO), soit le contenu JPEG lui-même."""

    url: str | None = None
    content: bytes | None = None


class GetAlertPhoto:
    def __init__(self, repository: AlertRepository, photos: PhotoStorage) -> None:
        self._get_alert = GetAlert(repository)
        self._photos = photos

    def __call__(self, event_id: UUID) -> AlertPhoto:
        alert = self._get_alert(event_id)
        url = self._photos.temporary_url(alert.photo_key)
        if url is not None:
            return AlertPhoto(url=url)
        return AlertPhoto(content=self._photos.load(alert.photo_key))
