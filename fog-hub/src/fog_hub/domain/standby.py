"""Fog-hub de secours : quel hub est actif ?

Chaque hub publie un heartbeat (priorité, actif ou non). Règle commune, sans chef :
le hub vivant de plus petite priorité est actif (égalité : le plus petit nom).
Un hub est perdu s'il n'a rien envoyé depuis `HUB_TIMEOUT_S`, ou dès son last will.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Mapping

HUB_HEARTBEAT_PERIOD_S = 2.0
HUB_TIMEOUT_S = 10.0


@dataclass(frozen=True)
class HubHeartbeat:
    hub_node: str
    priority: int = 1
    active: bool = False
    online: bool = True
    sent_at: str = ""

    def to_payload(self) -> dict[str, Any]:
        return {
            "hub_node": self.hub_node,
            "online": self.online,
            "priority": self.priority,
            "active": self.active,
            "sent_at": self.sent_at
            or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    @classmethod
    def from_payload(cls, data: Mapping[str, Any]) -> "HubHeartbeat":
        return cls(
            hub_node=str(data["hub_node"]),
            priority=int(data.get("priority", 1)),
            active=bool(data.get("active", False)),
            online=bool(data.get("online", True)),
            sent_at=str(data.get("sent_at", "")),
        )


def should_be_active(
    me: str, my_priority: int, alive_peers: Mapping[str, HubHeartbeat]
) -> bool:
    """Vrai si aucun autre hub vivant n'a une meilleure place (priorité, puis nom)."""
    mine = (my_priority, me)
    return all(
        (hb.priority, hub) > mine
        for hub, hb in alive_peers.items()
        if hub != me and hb.online
    )
