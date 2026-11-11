"""Main entry point for fog-hub daemon."""

import logging
import signal
import sys
import time
from typing import Any

from fog_hub.adapters.clip_store import LocalClipStore
from fog_hub.adapters.mqtt_cloud_publisher import MQTTCloudPublisher
from fog_hub.adapters.mqtt_subscriber import MQTTSubscriber
from fog_hub.adapters.siren import ConsoleSiren
from fog_hub.adapters.sqlite_outbox import SQLiteOutbox
from fog_hub.application.evaluate_tracks import evaluate_tracks
from fog_hub.application.flush_outbox import flush_outbox
from fog_hub.application.raise_alert import raise_alert
from fog_hub.config import HubConfig

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("fog-hub")


class HubDaemon:
    def __init__(self, config: HubConfig) -> None:
        self.config = config
        self.running = False

        self.outbox = SQLiteOutbox(db_path=config.outbox_db_path)
        self.clip_store = LocalClipStore(storage_dir=config.clips_dir)
        self.siren = ConsoleSiren()
        self.cloud_publisher = MQTTCloudPublisher(
            host=config.cloud_mqtt_host,
            port=config.cloud_mqtt_port,
        )

        self.subscriber = MQTTSubscriber(
            host=config.local_mqtt_host,
            port=config.local_mqtt_port,
            site=config.site,
            on_tracks=self.handle_tracks,
            on_candidate=self.handle_candidate,
        )

    def handle_tracks(self, topic: str, payload: dict[str, Any]) -> None:
        """Processes continuous track stream from edge nodes."""
        camera_id = payload.get("camera_id", "unknown")
        tracks = payload.get("tracks", [])
        logger.debug("Reçu %d pistes de %s sur %s", len(tracks), camera_id, topic)

    def handle_candidate(self, topic: str, payload: dict[str, Any]) -> None:
        """Processes candidate events (potential violence or incident) from edge nodes."""
        logger.info("Candidat suspect reçu sur %s : %s", topic, payload.get("candidate_type"))
        alert = evaluate_tracks(
            persons=[],
            vehicles=[],
            candidates=[payload],
            site=self.config.site,
            hub_node=self.config.hub_node,
            camera_ids=[payload.get("camera_id", "cam-01")],
        )
        if alert:
            if alert.get("severity") == "critical":
                self.siren.activate(reason="Incident critique", severity="critical")
            raise_alert(alert=alert, publisher=self.cloud_publisher, outbox=self.outbox)

    def start(self) -> None:
        self.running = True
        logger.info("Démarrage du nœud Fog Hub [%s] pour le site [%s]", self.config.hub_node, self.config.site)

        self.cloud_publisher.connect()
        self.subscriber.start()

        try:
            while self.running:
                time.sleep(5)
                # Périodiquement vider l'outbox si le cloud est joignable
                if self.cloud_publisher.is_connected() and self.outbox.count_pending() > 0:
                    sent = flush_outbox(self.cloud_publisher, self.outbox)
                    if sent > 0:
                        logger.info("Outbox vidée : %d alertes transmises au cloud", sent)
        except KeyboardInterrupt:
            pass
        finally:
            self.stop()

    def stop(self) -> None:
        logger.info("Arrêt du nœud Fog Hub...")
        self.running = False
        self.subscriber.stop()
        self.cloud_publisher.disconnect()
        self.outbox.close()


def main() -> None:
    config = HubConfig.from_env()
    daemon = HubDaemon(config)

    def sig_handler(sig: int, frame: Any) -> None:
        daemon.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, sig_handler)
    signal.signal(signal.SIGTERM, sig_handler)

    daemon.start()


if __name__ == "__main__":
    main()

