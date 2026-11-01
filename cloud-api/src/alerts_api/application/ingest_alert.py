from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID

from alerts_api.domain.alert import Alert, BoundingBox, photo_key_for, validate_photo
from alerts_api.domain.ports import AlertRepository, Clock, PhotoStorage


@dataclass(frozen=True)
class NewAlert:
    """Événement reçu du fog, photo déjà décodée."""

    event_id: UUID
    site: str
    camera_id: str
    fog_node: str
    label: str
    confidence: float
    bbox: list[int]
    detected_at: datetime
    photo: bytes


class IngestOutcome(Enum):
    STORED = "stored"
    DUPLICATE = "duplicate"


@dataclass(frozen=True)
class IngestResult:
    outcome: IngestOutcome
    event_id: UUID


class IngestAlert:
    """Recevoir l'événement → stocker la photo → enregistrer l'alerte.

    Idempotent : un event_id déjà reçu (livraison QoS 1 en double, rejeu de l'outbox du fog)
    est ignoré sans réécrire quoi que ce soit.
    """

    def __init__(self, repository: AlertRepository, photos: PhotoStorage, clock: Clock) -> None:
        self._repository = repository
        self._photos = photos
        self._clock = clock

    def __call__(self, new: NewAlert) -> IngestResult:
        if self._repository.exists(new.event_id):
            return IngestResult(IngestOutcome.DUPLICATE, new.event_id)

        alert = Alert(
            event_id=new.event_id,
            site=new.site,
            camera_id=new.camera_id,
            fog_node=new.fog_node,
            label=new.label,
            confidence=new.confidence,
            bbox=BoundingBox.from_list(new.bbox),
            detected_at=new.detected_at,
            photo_key=photo_key_for(new.site, new.camera_id, new.event_id),
            received_at=self._clock.now(),
        )
        validate_photo(new.photo)

        self._photos.save(alert.photo_key, new.photo)
        if not self._repository.add(alert):
            return IngestResult(IngestOutcome.DUPLICATE, new.event_id)
        return IngestResult(IngestOutcome.STORED, new.event_id)
