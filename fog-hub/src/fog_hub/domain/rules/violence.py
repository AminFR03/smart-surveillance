"""Règle violence : lit les candidats envoyés par fog-edge (contracts/candidate-event.schema.json).

Seuil réglé sur nos mesures (pose YOLOv8n, 5 i/s) :
- gens qui discutent (EPFL, airtlab normal) : vitesse des poignets ≤ 3,41 dans tous les cas ;
- bagarres jouées (airtlab) : jusqu'à 9,0, dont 8 candidats ≥ 4,1.
Un seuil de 4,0 donne 0 fausse alarme sur ces scènes normales.
"""

from dataclasses import dataclass
from typing import Any

FIGHT_WRIST_SPEED = 4.0  # en longueurs de torse par seconde


@dataclass(frozen=True)
class ViolenceRule:
    fight_wrist_speed: float = FIGHT_WRIST_SPEED

    def evaluate(self, candidate: dict[str, Any]) -> list[str]:
        kind = candidate.get("type", "")
        features = candidate.get("features") or {}
        reasons: list[str] = []
        if kind == "fast_arms" and float(features.get("wrist_speed_max", 0.0)) >= (
            self.fight_wrist_speed
        ):
            reasons.append("fight")
        if kind == "person_down" or features.get("is_person_down") is True:
            reasons.append("person_down")
        if kind == "vehicle_impact":
            reasons.append("vehicle_impact")
        return reasons


def evaluate_violence(candidates: list[dict[str, Any]]) -> list[str]:
    """Raisons de toutes les règles violence pour une liste de candidats."""
    rule = ViolenceRule()
    return sorted(
        {reason for candidate in candidates for reason in rule.evaluate(candidate)}
    )
