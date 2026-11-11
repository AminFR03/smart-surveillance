"""Cas d'usage : transformer les messages des caméras (pistes, candidats) en détections.

Les règles (rôdeur, zone interdite, bagarre, personne au sol) regardent chaque caméra.
La combinaison des caméras, le score et l'envoi sont faits par raise_alert.AlertDispatcher.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from fog_hub.domain.rules.intrusion import IntrusionRule
from fog_hub.domain.rules.loitering import LoiteringRule
from fog_hub.domain.rules.violence import ViolenceRule
from fog_hub.domain.track_state import Detection, TrackSnapshot
from fog_hub.domain.zones import Zone

VEHICLES = {"car", "truck", "bus", "motorcycle"}
FORGET_AFTER_S = 30.0  # une piste invisible depuis 30 s est oubliée


def parse_timestamp(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


@dataclass
class HubEngine:
    zones: dict[str, list[Zone]] = field(default_factory=dict)
    intrusion: IntrusionRule = field(default_factory=IntrusionRule)
    loitering: LoiteringRule = field(default_factory=LoiteringRule)
    violence: ViolenceRule = field(default_factory=ViolenceRule)
    _last_seen: dict[tuple[str, int], datetime] = field(default_factory=dict)

    def on_tracks(self, payload: dict[str, Any]) -> list[Detection]:
        """Un message surveillance/{site}/{camera_id}/tracks (contrat track-event)."""
        camera_id = str(payload["camera_id"])
        now = parse_timestamp(str(payload["frame_ts"]))
        snapshots = [
            TrackSnapshot(
                track_id=int(t["track_id"]),
                label=str(t["label"]),
                bbox=[float(v) for v in t["bbox"]],
                confidence=float(t["confidence"]),
                camera_id=camera_id,
                captured_at=now,
            )
            for t in payload.get("tracks", [])
        ]
        persons = [s for s in snapshots if s.label == "person"]
        vehicles = [s for s in snapshots if s.label in VEHICLES]

        detections: list[Detection] = []
        for person in persons:
            self._last_seen[(camera_id, person.track_id)] = now
            zone = self.intrusion.evaluate(person, self.zones.get(camera_id, []))
            if zone is not None:
                detections.append(
                    Detection(
                        camera_id,
                        "intrusion",
                        ("restricted_zone",),
                        (person.track_id,),
                        zone,
                        now,
                    )
                )
            reasons, cars = self.loitering.evaluate(person, vehicles)
            if reasons:
                detections.append(
                    Detection(
                        camera_id,
                        "loitering",
                        tuple(reasons),
                        (person.track_id, *cars),
                        None,
                        now,
                    )
                )
        self._forget_old_tracks(now)
        return detections

    def on_candidate(self, payload: dict[str, Any]) -> list[Detection]:
        """Un message surveillance/{site}/{camera_id}/candidates (contrat candidate-event)."""
        reasons = self.violence.evaluate(payload)
        if not reasons:
            return []
        return [
            Detection(
                camera_id=str(payload["camera_id"]),
                event_type="violence",
                reasons=tuple(reasons),
                track_ids=tuple(int(t) for t in payload.get("track_ids", [])),
                zone=None,
                detected_at=parse_timestamp(str(payload["frame_ts"])),
                keyframes_jpeg_base64=tuple(payload.get("keyframes_jpeg_base64") or ()),
            )
        ]

    def _forget_old_tracks(self, now: datetime) -> None:
        limit = now - timedelta(seconds=FORGET_AFTER_S)
        for camera_id, track_id in [
            k for k, seen in self._last_seen.items() if seen < limit
        ]:
            del self._last_seen[(camera_id, track_id)]
            self.intrusion.forget(camera_id, track_id)
            self.loitering.forget(camera_id, track_id)
