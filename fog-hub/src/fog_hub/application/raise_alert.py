"""Cas d'usage : d'une détection à une alerte v2 envoyée au cloud.

- anti-spam : une seule alerte par (caméra, type) pendant le cooldown, sauf si c'est plus grave ;
- multi-caméras : le même événement vu par une autre caméra dans les 10 s → bonus multi_camera
  (bagarre ; intrusion seulement dans la même zone ; voir `_same_incident`) ;
- nuit : bonus seulement s'il y a déjà une vraie raison (contrat v2) ;
- une alerte envoyée n'est jamais modifiée : une aggravation = une nouvelle alerte.
"""

import base64
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from pathlib import Path
from typing import Any, Callable, Optional, Protocol, Sequence

from fog_hub.domain.ports import AlertPublisher, LocalSiren, OutboxStorage
from fog_hub.domain.scoring import DEFAULT_REASON_WEIGHTS, classify, compute_score
from fog_hub.domain.track_state import Detection

logger = logging.getLogger(__name__)

BONUS_REASONS = {"night", "multi_camera"}
SEVERITY_RANK = {"info": 0, "suspect": 1, "critical": 2}


class KeyframeSource(Protocol):
    def keyframes(self, camera_ids: Sequence[str]) -> list[str]: ...


@dataclass(frozen=True)
class NightHours:
    start: time = time(21, 0)
    end: time = time(6, 0)

    def contains(self, moment: datetime) -> bool:
        local = moment.astimezone().time()
        if self.start <= self.end:
            return self.start <= local < self.end
        return local >= self.start or local < self.end


def raise_alert(
    alert: dict[str, Any],
    publisher: AlertPublisher,
    outbox: OutboxStorage,
    topic: str = "surveillance/{site}/hub/alerts",
) -> bool:
    """Envoie l'alerte au cloud ; si le cloud est injoignable, la garde dans l'outbox.

    Retourne True si l'alerte est partie tout de suite.
    """
    resolved_topic = topic.format(site=alert.get("site", "unknown"))
    if publisher.is_connected():
        try:
            publisher.publish_alert(alert)
            return True
        except Exception as exc:
            logger.warning(
                "Envoi de l'alerte impossible (%s) : elle va dans l'outbox", exc
            )
    outbox.save(topic=resolved_topic, payload=alert, qos=1)
    return False


@dataclass
class AlertDispatcher:
    site: str
    hub_node: str
    publisher: AlertPublisher
    outbox: OutboxStorage
    keyframes: KeyframeSource
    siren: Optional[LocalSiren] = None
    cooldown_s: float = 30.0
    correlation_s: float = 10.0
    night: NightHours = field(default_factory=NightHours)
    on_alert: Optional[Callable[[dict[str, Any]], None]] = None
    _last_sent: dict[tuple[str, str], tuple[datetime, str]] = field(
        default_factory=dict
    )
    _recent: list[Detection] = field(default_factory=list)

    def handle(self, detection: Detection) -> Optional[dict[str, Any]]:
        """Retourne l'alerte envoyée, ou None si l'anti-spam l'a bloquée."""
        cameras, track_ids = self._correlate(detection)
        reasons = list(detection.reasons)
        if len(cameras) > 1:
            reasons.append("multi_camera")
        if self.night.contains(detection.detected_at):
            reasons.append("night")
        if not set(reasons) - BONUS_REASONS:
            return None  # des bonus seuls ne font jamais une alerte
        score = compute_score(sorted(set(reasons)), DEFAULT_REASON_WEIGHTS)
        severity = classify(score)

        key = (detection.camera_id, detection.event_type)
        last = self._last_sent.get(key)
        if last is not None:
            elapsed = (detection.detected_at - last[0]).total_seconds()
            if (
                elapsed < self.cooldown_s
                and SEVERITY_RANK[severity] <= SEVERITY_RANK[last[1]]
            ):
                return None
        # L'alerte couvre toutes ses caméras : aucune ne doit la renvoyer pendant le cooldown.
        for camera_id in cameras:
            self._last_sent[(camera_id, detection.event_type)] = (
                detection.detected_at,
                severity,
            )

        alert = {
            "schema_version": 2,
            "event_id": str(uuid.uuid4()),
            "site": self.site,
            "hub_node": self.hub_node,
            "event_type": detection.event_type,
            "severity": severity,
            "score": score,
            "reasons": sorted(set(reasons)),
            "cameras": cameras,
            "track_ids": track_ids,
            "zone": detection.zone,
            "detected_at": detection.detected_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "keyframes_jpeg_base64": self._keyframes(detection, cameras),
            "clip_available": False,
        }
        sent = raise_alert(alert, self.publisher, self.outbox)
        logger.info(
            "Alerte %s %s score %d %s (%s)",
            severity,
            detection.event_type,
            score,
            ",".join(cameras),
            "envoyée" if sent else "gardée dans l'outbox",
        )
        if severity == "critical" and self.siren is not None:
            self.siren.activate(
                reason=f"{detection.event_type} ({', '.join(cameras)})",
                severity=severity,
            )
        if self.on_alert is not None:
            self.on_alert(alert)
        return alert

    def _correlate(self, detection: Detection) -> tuple[list[str], list[int]]:
        limit = detection.detected_at - timedelta(seconds=self.correlation_s)
        self._recent = [d for d in self._recent if d.detected_at >= limit]
        others = [
            d
            for d in self._recent
            if d.camera_id != detection.camera_id and _same_incident(d, detection)
        ]
        self._recent.append(detection)
        cameras = sorted({detection.camera_id, *(d.camera_id for d in others)})
        track_ids = sorted(set(detection.track_ids))
        return cameras, track_ids

    def _keyframes(self, detection: Detection, cameras: list[str]) -> list[str]:
        frames = [f for f in detection.keyframes_jpeg_base64 if len(f) <= 204_800]
        if len(frames) < 3:
            # La caméra qui a vu l'événement d'abord : sa photo est la première affichée.
            ordered = [detection.camera_id] + [
                c for c in cameras if c != detection.camera_id
            ]
            frames += self.keyframes.keyframes(ordered)
        return frames[:3] or [PLACEHOLDER_JPEG]


def _same_incident(a: Detection, b: Detection) -> bool:
    """Deux caméras voient-elles le même événement ? Sans ré-identification des personnes :
    - bagarre : oui si les deux la voient dans les 10 s (c'est ce qui la rend critique) ;
    - intrusion : seulement dans la MÊME zone (une zone vue par deux caméras porte le même
      nom dans leurs deux fichiers) ; deux zones différentes = deux personnes différentes ;
    - rôdeur : jamais (rien ne prouve que c'est la même personne).
    """
    if a.event_type != b.event_type:
        return False
    if a.event_type == "violence":
        return True
    if a.event_type == "intrusion":
        return a.zone is not None and a.zone == b.zone
    return False


# Image grise « pas d'image » (160×90) : le contrat exige au moins une image clé, même si
# aucune caméra ne répond. Fichier livré avec le paquet (pyproject : package-data).
PLACEHOLDER_JPEG = base64.b64encode(
    (Path(__file__).resolve().parents[1] / "assets" / "no_image.jpg").read_bytes()
).decode("ascii")
