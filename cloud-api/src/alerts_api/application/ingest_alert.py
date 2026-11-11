from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from uuid import UUID

from alerts_api.domain.alert import Alert, keyframe_key_for, validate_photo
from alerts_api.domain.ports import AlertRepository, Clock, PhotoStorage


@dataclass(frozen=True)
class NewAlert:
    """Alerte reçue du fog-hub, images clés déjà décodées."""

    event_id: UUID
    site: str
    hub_node: str
    event_type: str
    severity: str
    score: int
    reasons: list[str]
    cameras: list[str]
    track_ids: list[int]
    zone: str | None
    detected_at: datetime
    keyframes: list[bytes]
    clip_available: bool


class IngestOutcome(Enum):
    STORED = "stored"
    DUPLICATE = "duplicate"


@dataclass(frozen=True)
class IngestResult:
    outcome: IngestOutcome
    event_id: UUID


class IngestAlert:
    """Recevoir l'alerte → stocker les images clés → enregistrer l'alerte.

    Idempotent : un event_id déjà reçu (livraison QoS 1 en double, rejeu de l'outbox du hub)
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
            hub_node=new.hub_node,
            event_type=new.event_type,
            severity=new.severity,
            score=new.score,
            reasons=tuple(new.reasons),
            cameras=tuple(new.cameras),
            track_ids=tuple(new.track_ids),
            zone=new.zone,
            detected_at=new.detected_at,
            received_at=self._clock.now(),
            keyframe_keys=tuple(
                keyframe_key_for(new.site, new.event_id, index)
                for index in range(len(new.keyframes))
            ),
            clip_available=new.clip_available,
        )
        for keyframe in new.keyframes:
            validate_photo(keyframe)

        for key, keyframe in zip(alert.keyframe_keys, new.keyframes, strict=True):
            self._photos.save(key, keyframe)
        if not self._repository.add(alert):
            return IngestResult(IngestOutcome.DUPLICATE, new.event_id)
        return IngestResult(IngestOutcome.STORED, new.event_id)
