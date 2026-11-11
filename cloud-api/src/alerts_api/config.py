from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Toute la configuration vient des variables d'environnement (voir .env.example)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # "memory" : aucun service externe, pratique pour développer le dashboard.
    # "external" : PostgreSQL + MinIO (pile Docker Compose ou Kubernetes).
    storage_backend: Literal["memory", "external"] = "memory"

    # Valeur de développement local uniquement ; en prod, DATABASE_URL vient d'un Secret.
    database_url: str = (
        "postgresql+psycopg://alerts:alerts@localhost:5432/alerts"  # pragma: allowlist secret
    )

    minio_endpoint: str = "localhost:9000"
    minio_public_endpoint: str | None = None
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"  # pragma: allowlist secret
    minio_bucket: str = "alert-photos"
    minio_secure: bool = False
    minio_region: str = "us-east-1"
    photo_url_ttl_seconds: int = Field(default=300, ge=10, le=3600)

    mqtt_enabled: bool = False
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_username: str | None = None
    mqtt_password: str | None = None
    mqtt_topic: str = "$share/alerts-api/surveillance/+/hub/alerts"
    mqtt_client_id: str | None = None

    cors_origins: list[str] = ["http://localhost:5173"]
    log_level: str = "INFO"
