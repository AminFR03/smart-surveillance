"""Fog-hub : reçoit les pistes et candidats des caméras, applique les règles, envoie les alertes.

    python -m fog_hub.main --zones-dir ../fog-edge/config/epfl
    (ou fog-hub/run_hub.py, sans installation)

Toutes les options ont une variable d'environnement équivalente (voir --help).
"""

import argparse
import logging
import os
import signal
import threading
import time
from pathlib import Path
from typing import Any, Mapping, Optional, Sequence

from fog_hub.adapters.http_snapshots import HttpSnapshotSource, parse_snapshot_urls
from fog_hub.adapters.mqtt_cloud_publisher import MQTTCloudPublisher
from fog_hub.adapters.mqtt_hub_link import MqttHubLink
from fog_hub.adapters.mqtt_subscriber import MQTTSubscriber
from fog_hub.adapters.siren import ConsoleSiren
from fog_hub.adapters.sqlite_outbox import SQLiteOutbox
from fog_hub.application.evaluate_tracks import HubEngine
from fog_hub.application.flush_outbox import flush_outbox
from fog_hub.application.raise_alert import AlertDispatcher, NightHours
from fog_hub.application.standby_gate import StandbyGate
from fog_hub.domain.rules.violence import FIGHT_WRIST_SPEED, ViolenceRule
from fog_hub.domain.standby import HUB_HEARTBEAT_PERIOD_S, HubHeartbeat
from fog_hub.domain.zones import load_zones_dir

logger = logging.getLogger("fog-hub")

DEFAULT_CAMERAS = ("cam-01", "cam-02", "cam-03")
DEFAULT_SNAPSHOTS = ",".join(
    f"{cam}=http://127.0.0.1:{8101 + i}/snapshot.jpg"
    for i, cam in enumerate(DEFAULT_CAMERAS)
)


def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    env = os.getenv
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--site", default=env("SITE", "parking-nord"))
    parser.add_argument("--hub-node", default=env("FOG_NODE", "hub-1"))
    parser.add_argument(
        "--priority",
        type=int,
        default=int(env("HUB_PRIORITY", "1")),
        help="1 = hub principal, 2 = hub de secours (actif seulement si le 1 tombe)",
    )
    parser.add_argument(
        "--mqtt-host",
        default=env("LOCAL_MQTT_HOST", "127.0.0.1"),
        help="broker local (caméras -> hub)",
    )
    parser.add_argument(
        "--mqtt-port", type=int, default=int(env("LOCAL_MQTT_PORT", "1883"))
    )
    parser.add_argument(
        "--cloud-host",
        default=env("CLOUD_MQTT_HOST", ""),
        help="broker cloud (hub -> cloud) ; vide = le même que --mqtt-host",
    )
    parser.add_argument(
        "--cloud-port", type=int, default=int(env("CLOUD_MQTT_PORT", "1883"))
    )
    parser.add_argument(
        "--zones-dir",
        type=Path,
        default=Path(env("ZONES_DIR", "")) if env("ZONES_DIR") else None,
        help="dossier des fichiers <camera_id>.zones.yaml (zones interdites)",
    )
    parser.add_argument(
        "--snapshots",
        default=env("SNAPSHOT_URLS", DEFAULT_SNAPSHOTS),
        help="images clés : cam-01=http://...:8101/snapshot.jpg,cam-02=... "
        "(plusieurs adresses par caméra séparées par |, essayées dans l'ordre)",
    )
    parser.add_argument(
        "--fight-wrist-speed",
        type=float,
        default=float(env("FIGHT_WRIST_SPEED", str(FIGHT_WRIST_SPEED))),
        help="seuil de vitesse des poignets pour une bagarre",
    )
    parser.add_argument(
        "--cooldown",
        type=float,
        default=float(env("COOLDOWN_SECONDS", "30")),
        help="secondes sans nouvelle alerte du même type par caméra",
    )
    parser.add_argument(
        "--night",
        default=env("NIGHT_HOURS", "21-6"),
        help="heures de nuit, ex. 21-6 ; 'none' pour jamais",
    )
    parser.add_argument(
        "--outbox", default=env("OUTBOX_DB_PATH", "data/fog_hub_outbox.db")
    )
    return parser.parse_args(argv)


def parse_night(value: str) -> NightHours:
    from datetime import time as clock

    if value.strip().lower() in ("none", "off", ""):
        return NightHours(clock(0, 0), clock(0, 0))
    start, end = (int(part) for part in value.split("-", 1))
    return NightHours(clock(start % 24, 0), clock(end % 24, 0))


class HubDaemon:
    def __init__(self, args: argparse.Namespace) -> None:
        self.running = False
        cameras = sorted(parse_snapshot_urls(args.snapshots)) or list(DEFAULT_CAMERAS)
        zones = load_zones_dir(args.zones_dir, cameras)
        for camera_id, camera_zones in zones.items():
            names = [z.name for z in camera_zones if z.kind == "restricted"]
            logger.info(
                "[%s] zones interdites : %s", camera_id, ", ".join(names) or "aucune"
            )
        if args.zones_dir is not None and not zones:
            logger.warning("Aucun fichier de zones trouvé dans %s", args.zones_dir)

        self.outbox = SQLiteOutbox(db_path=args.outbox)
        self.publisher = MQTTCloudPublisher(
            host=args.cloud_host or args.mqtt_host,
            port=args.cloud_port,
            client_id=f"fog-hub-cloud-{args.hub_node}",  # un nom par hub (principal, secours)
        )
        self.engine = HubEngine(
            zones=zones, violence=ViolenceRule(args.fight_wrist_speed)
        )
        self.dispatcher = AlertDispatcher(
            site=args.site,
            hub_node=args.hub_node,
            publisher=self.publisher,
            outbox=self.outbox,
            keyframes=HttpSnapshotSource(parse_snapshot_urls(args.snapshots)),
            siren=ConsoleSiren(),
            cooldown_s=args.cooldown,
            night=parse_night(args.night),
        )
        self.subscriber = MQTTSubscriber(
            host=args.mqtt_host,
            port=args.mqtt_port,
            site=args.site,
            on_tracks=self.handle_tracks,
            on_candidate=self.handle_candidate,
            hub_node=args.hub_node,
        )
        self.gate = StandbyGate(hub_node=args.hub_node, priority=args.priority)
        self.hub_link = MqttHubLink(
            args.mqtt_host,
            args.mqtt_port,
            args.site,
            args.hub_node,
            self.handle_hub_heartbeat,
        )
        self._lock = (
            threading.Lock()
        )  # les règles gardent un état : un message à la fois

    def handle_hub_heartbeat(self, payload: Mapping[str, Any]) -> None:
        try:
            heartbeat = HubHeartbeat.from_payload(payload)
        except (KeyError, TypeError, ValueError):
            return
        self.gate.on_peer(heartbeat, time.monotonic())

    def handle_tracks(self, _topic: str, payload: dict[str, Any]) -> None:
        self._process(lambda: self.engine.on_tracks(payload))

    def handle_candidate(self, _topic: str, payload: dict[str, Any]) -> None:
        logger.info(
            "Candidat %s de %s (poignets %.1f)",
            payload.get("type"),
            payload.get("camera_id"),
            float((payload.get("features") or {}).get("wrist_speed_max", 0.0)),
        )
        self._process(lambda: self.engine.on_candidate(payload))

    def _process(self, evaluate: Any) -> None:
        try:
            with self._lock:
                for detection in evaluate():
                    # hub de secours : règles à jour, mais alertes gardées en réserve
                    if self.gate.offer(detection, time.monotonic()):
                        self.dispatcher.handle(detection)
        except Exception:
            logger.exception("Message ignoré : erreur dans les règles")

    def run(self) -> None:
        self.running = True
        self.publisher.connect()
        self.subscriber.start()
        self.hub_link.connect()
        logger.info(
            "Fog-hub démarré (%s, priorité %d) : en attente des pistes des caméras",
            self.gate.hub_node,
            self.gate.priority,
        )
        last_beat = float("-inf")
        try:
            while self.running:
                time.sleep(1)
                now = time.monotonic()
                was_active = self.gate.active
                replay = self.gate.tick(now)
                if replay:
                    with self._lock:
                        for detection in replay:
                            self.dispatcher.handle(detection)
                if (
                    self.gate.active != was_active
                    or now - last_beat >= HUB_HEARTBEAT_PERIOD_S
                ):
                    self.hub_link.publish(self.gate.heartbeat())
                    last_beat = now
                if self.publisher.is_connected() and self.outbox.count_pending() > 0:
                    sent = flush_outbox(self.publisher, self.outbox)
                    if sent:
                        logger.info(
                            "Outbox vidée : %d alertes transmises au cloud", sent
                        )
        finally:
            self.hub_link.close(self.gate.heartbeat(online=False))
            self.subscriber.stop()
            self.publisher.disconnect()
            self.outbox.close()
            logger.info("Fog-hub arrêté")

    def stop(self) -> None:
        self.running = False


def main(argv: Optional[Sequence[str]] = None) -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    daemon = HubDaemon(parse_args(argv))
    signal.signal(signal.SIGINT, lambda *_: daemon.stop())
    signal.signal(signal.SIGTERM, lambda *_: daemon.stop())
    daemon.run()


if __name__ == "__main__":
    main()
