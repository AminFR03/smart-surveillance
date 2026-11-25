"""Configuration settings for fog-hub loaded from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class HubConfig:
    site: str
    hub_node: str
    local_mqtt_host: str
    local_mqtt_port: int
    cloud_mqtt_host: str
    cloud_mqtt_port: int
    cloud_api_url: str
    outbox_db_path: str
    clips_dir: str
    cooldown_seconds: float
    log_level: str

    @classmethod
    def from_env(cls) -> "HubConfig":
        return cls(
            site=os.getenv("SITE", "parking-nord").strip(),
            hub_node=os.getenv("FOG_NODE", "hub-1").strip(),
            local_mqtt_host=os.getenv(
                "LOCAL_MQTT_HOST", os.getenv("MQTT_HOST", "localhost")
            ).strip(),
            local_mqtt_port=int(
                os.getenv("LOCAL_MQTT_PORT", os.getenv("MQTT_PORT", "1883"))
            ),
            cloud_mqtt_host=os.getenv("CLOUD_MQTT_HOST", "mosquitto-cloud").strip(),
            cloud_mqtt_port=int(os.getenv("CLOUD_MQTT_PORT", "1883")),
            cloud_api_url=os.getenv("CLOUD_API_URL", "http://localhost:8000").strip(),
            outbox_db_path=os.getenv(
                "OUTBOX_DB_PATH", "data/fog_hub_outbox.db"
            ).strip(),
            clips_dir=os.getenv("CLIPS_DIR", "data/clips").strip(),
            cooldown_seconds=float(os.getenv("COOLDOWN_SECONDS", "30.0")),
            log_level=os.getenv("LOG_LEVEL", "INFO").strip().upper(),
        )
