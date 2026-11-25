"""Les nœuds fog-edge se connaissent entre eux : heartbeat, table des pairs, reprise de caméra.

Chaque nœud publie toutes les 2 s un heartbeat (vivant, caméras lancées, caméras qu'il sait
lancer, CPU). Tous les nœuds lisent les heartbeats des autres et appliquent **la même règle**
(`desired_cameras`) : sans chef, chacun arrive à la même décision sur qui lance quelle caméra.

Règle de reprise :
- une caméra appartient à son nœud principal tant qu'il est vivant ;
- s'il tombe (plus de heartbeat depuis `timeout_s`, ou last will « offline »), le nœud de secours
  vivant le moins chargé la reprend (égalité : le plus petit `node_id`) ;
- un nœud jamais vu n'est pas « en panne » : il n'est pas encore lancé, on ne prend pas sa caméra ;
- si quelqu'un la fait déjà tourner, on ne la lance pas une deuxième fois ;
- quand le principal revient, le secours la rend, puis le principal la relance (pas de doublon,
  et le port du flux vidéo est libre).
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Collection, Mapping, Optional

HEARTBEAT_PERIOD_S = 2.0
PEER_TIMEOUT_S = 10.0


@dataclass(frozen=True)
class NodeHeartbeat:
    node_id: str
    online: bool = True
    running: tuple[str, ...] = ()  # caméras qui tournent sur ce nœud
    capable: tuple[
        str, ...
    ] = ()  # caméras que ce nœud sait lancer (principales + secours)
    cpu_percent: Optional[float] = None
    sent_at: str = ""
    pose_worker: bool = False  # ce nœud calcule la pose pour les autres (offloading)

    def to_payload(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "online": self.online,
            "running": list(self.running),
            "capable": list(self.capable),
            "cpu_percent": self.cpu_percent,
            "pose_worker": self.pose_worker,
            "sent_at": self.sent_at
            or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }

    @classmethod
    def from_payload(cls, data: Mapping[str, Any]) -> "NodeHeartbeat":
        cpu = data.get("cpu_percent")
        return cls(
            node_id=str(data["node_id"]),
            online=bool(data.get("online", True)),
            running=tuple(str(c) for c in data.get("running") or ()),
            capable=tuple(str(c) for c in data.get("capable") or ()),
            cpu_percent=float(cpu) if isinstance(cpu, (int, float)) else None,
            sent_at=str(data.get("sent_at", "")),
            pose_worker=bool(data.get("pose_worker", False)),
        )


@dataclass
class PeerTable:
    """Derniers heartbeats reçus des autres nœuds, avec l'heure locale de réception."""

    timeout_s: float = PEER_TIMEOUT_S
    _peers: dict[str, tuple[NodeHeartbeat, float]] = field(default_factory=dict)

    def update(self, heartbeat: NodeHeartbeat, now: float) -> None:
        self._peers[heartbeat.node_id] = (heartbeat, now)

    def alive(self, now: float) -> dict[str, NodeHeartbeat]:
        return {
            node_id: hb
            for node_id, (hb, seen) in self._peers.items()
            if hb.online and now - seen <= self.timeout_s
        }

    def known(self) -> list[str]:
        return sorted(self._peers)


def desired_cameras(
    me: str,
    capable: frozenset[str],
    running: frozenset[str],
    primary_of: Mapping[str, str],
    peers: Mapping[str, NodeHeartbeat],
    known: Optional[Collection[str]] = None,
) -> set[str]:
    """Caméras que le nœud `me` doit faire tourner, vu les pairs vivants `peers` (sans `me`).

    `known` : nœuds déjà entendus au moins une fois (vivants ou morts). None = tous.
    """
    others = {node_id: hb for node_id, hb in peers.items() if node_id != me}
    wanted: set[str] = set()
    for camera in sorted(capable):
        primary = primary_of.get(camera)
        runners = sorted(n for n, hb in others.items() if camera in hb.running)

        if camera in running:
            # Je la fais déjà tourner : je la garde, sauf si je dois la rendre ou si un doublon
            # existe avec un nœud prioritaire (le principal, sinon le plus petit node_id).
            if primary != me and primary in others:
                continue  # le principal est revenu : je lui rends sa caméra
            if any(_has_priority(n, me, primary) for n in runners):
                continue
            wanted.add(camera)
            continue

        if runners:
            continue  # quelqu'un la fait déjà tourner : pas de doublon
        if primary == me or primary is None:
            wanted.add(camera)
            continue
        if primary in others:
            continue  # le principal est vivant : il s'en occupe
        if known is not None and primary not in known:
            continue  # jamais vu : pas encore lancé, ce n'est pas une panne
        if _takeover_owner(camera, me, running, others) == me:
            wanted.add(camera)
    return wanted


def _has_priority(other: str, me: str, primary: Optional[str]) -> bool:
    if other == primary:
        return True
    if me == primary:
        return False
    return other < me


def _takeover_owner(
    camera: str,
    me: str,
    running: frozenset[str],
    others: Mapping[str, NodeHeartbeat],
) -> str:
    """Le nœud de secours vivant le moins chargé (sans compter cette caméra), puis le plus petit id."""
    load = {me: len(running - {camera})}
    for node_id, hb in others.items():
        if camera in hb.capable:
            load[node_id] = len(set(hb.running) - {camera})
    return min(load, key=lambda node_id: (load[node_id], node_id))
