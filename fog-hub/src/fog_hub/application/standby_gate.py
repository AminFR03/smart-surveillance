"""Le « portail » du hub : envoyer les alertes si je suis actif, sinon les garder en réserve.

Un hub de secours reçoit les mêmes messages et tient ses règles à jour, mais n'envoie rien.
Quand il devient actif (le hub principal est tombé), il rejoue les détections reçues depuis le
dernier signe de vie du hub actif : les incidents de la panne ne sont pas perdus.
"""

import logging
import threading
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

from fog_hub.domain.standby import (
    HUB_TIMEOUT_S,
    HubHeartbeat,
    should_be_active,
)
from fog_hub.domain.track_state import Detection

logger = logging.getLogger(__name__)


@dataclass
class StandbyGate:
    hub_node: str
    priority: int = 1
    grace_s: float = 4.0  # au démarrage : le temps d'entendre les autres hubs
    timeout_s: float = HUB_TIMEOUT_S
    keep_s: float = 20.0  # détections gardées en réserve
    active: bool = False
    _started_at: Optional[float] = None
    _decided: bool = False
    _peers: dict[str, tuple[HubHeartbeat, float]] = field(default_factory=dict)
    _other_active_seen_at: float = float("-inf")
    _reserve: deque[tuple[float, Detection]] = field(default_factory=deque)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def on_peer(self, heartbeat: HubHeartbeat, now: float) -> None:
        if heartbeat.hub_node == self.hub_node:
            return
        with self._lock:
            self._peers[heartbeat.hub_node] = (heartbeat, now)
            if heartbeat.online and heartbeat.active:
                self._other_active_seen_at = now

    def alive_peers(self, now: float) -> dict[str, HubHeartbeat]:
        with self._lock:
            return {
                hub: hb
                for hub, (hb, seen) in self._peers.items()
                if hb.online and now - seen <= self.timeout_s
            }

    def offer(self, detection: Detection, now: float) -> bool:
        """True : à envoyer tout de suite. False : gardée en réserve (hub de secours)."""
        with self._lock:
            if self.active:
                return True
            self._reserve.append((now, detection))
            while self._reserve and now - self._reserve[0][0] > self.keep_s:
                self._reserve.popleft()
            return False

    def tick(self, now: float) -> list[Detection]:
        """Décide actif / secours. Retourne les détections à rejouer si je deviens actif."""
        if self._started_at is None:
            self._started_at = now
        if now - self._started_at < self.grace_s:
            return []
        peers = self.alive_peers(now)
        wanted = should_be_active(self.hub_node, self.priority, peers)
        with self._lock:
            first_decision = not self._decided
            self._decided = True
            if wanted == self.active:
                if first_decision and not wanted:
                    logger.info(
                        "[%s] hub de SECOURS (priorité %d) : en veille, prêt à reprendre",
                        self.hub_node,
                        self.priority,
                    )
                return []
            self.active = wanted
            if not wanted:
                self._reserve.clear()
                better = min(peers.values(), key=lambda hb: (hb.priority, hb.hub_node))
                logger.warning(
                    "[%s] %s est actif (priorité %d) : je passe en SECOURS",
                    self.hub_node,
                    better.hub_node,
                    better.priority,
                )
                return []
            replay = [
                d for seen, d in self._reserve if seen > self._other_active_seen_at
            ]
            self._reserve.clear()
        if self._other_active_seen_at == float("-inf"):
            logger.info("[%s] hub ACTIF (aucun autre hub actif)", self.hub_node)
        else:
            logger.warning(
                "[%s] REPRISE : le hub actif ne répond plus, je deviens ACTIF "
                "(%d détections de la panne rejouées)",
                self.hub_node,
                len(replay),
            )
        return replay

    def heartbeat(self, online: bool = True) -> HubHeartbeat:
        return HubHeartbeat(
            hub_node=self.hub_node,
            priority=self.priority,
            active=self.active and online,
            online=online,
        )
