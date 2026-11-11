"""Assemblage : choisit les adaptateurs selon la configuration et les branche aux cas d'usage."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import timedelta
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from minio import Minio
from sqlalchemy import create_engine

from alerts_api.adapters.inbound.http import health, routes
from alerts_api.adapters.inbound.mqtt.subscriber import AlertMessageHandler, MqttAlertSubscriber
from alerts_api.adapters.outbound.in_memory import InMemoryAlertRepository, InMemoryPhotoStorage
from alerts_api.adapters.outbound.minio_storage import MinioPhotoStorage
from alerts_api.adapters.outbound.postgres_repository import PostgresAlertRepository
from alerts_api.adapters.outbound.system_clock import SystemClock
from alerts_api.config import Settings
from alerts_api.container import Services
from alerts_api.domain.errors import AlertNotFound, InvalidAlert, InvalidQuery, KeyframeNotFound

API_VERSION = "2.0.0"


def build_services(settings: Settings) -> Services:
    if settings.storage_backend == "memory":
        return Services.build(InMemoryAlertRepository(), InMemoryPhotoStorage(), SystemClock())

    repository = PostgresAlertRepository(create_engine(settings.database_url, pool_pre_ping=True))
    photos = MinioPhotoStorage(
        client=_minio_client(settings, settings.minio_endpoint),
        public_client=(
            _minio_client(settings, settings.minio_public_endpoint)
            if settings.minio_public_endpoint
            else None
        ),
        bucket=settings.minio_bucket,
        url_ttl=timedelta(seconds=settings.photo_url_ttl_seconds),
    )
    photos.ensure_bucket()

    def check_ready() -> None:
        repository.ping()
        photos.ping()

    return Services.build(repository, photos, SystemClock(), check_ready=check_ready)


def _minio_client(settings: Settings, endpoint: str) -> Minio:
    parsed = urlparse(endpoint if "://" in endpoint else f"//{endpoint}")
    secure = parsed.scheme == "https" if parsed.scheme else settings.minio_secure
    return Minio(
        parsed.netloc,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=secure,
        region=settings.minio_region,
    )


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or Settings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.services = services or build_services(settings)
        subscriber = None
        if settings.mqtt_enabled:
            subscriber = MqttAlertSubscriber(settings, AlertMessageHandler(app.state.services))
            subscriber.start()
        try:
            yield
        finally:
            if subscriber is not None:
                subscriber.stop()

    app = FastAPI(
        title="Alerts API",
        version=API_VERSION,
        description="Reçoit les alertes du fog-hub, stocke les images clés dans MinIO et les "
        "métadonnées dans PostgreSQL, et les expose au tableau de bord.",
        lifespan=lifespan,
    )
    if services is not None:
        app.state.services = services
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    app.include_router(routes.router)
    app.include_router(health.router)
    _register_error_handlers(app)
    return app


def _register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AlertNotFound)
    @app.exception_handler(KeyframeNotFound)
    async def not_found(_request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(InvalidAlert)
    async def invalid_alert(request: Request, exc: InvalidAlert) -> JSONResponse:
        services: Services = request.app.state.services
        services.metrics.record_rejection("http")
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(InvalidQuery)
    async def invalid_query(_request: Request, exc: InvalidQuery) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})
