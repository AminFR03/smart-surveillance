import logging

from fastapi import APIRouter, Response, status
from fastapi.responses import JSONResponse

from alerts_api.adapters.inbound.http.dependencies import ServicesDep
from alerts_api.adapters.inbound.http.schemas import ErrorOut, HealthOut

router = APIRouter(tags=["operations"])
logger = logging.getLogger(__name__)


@router.get("/health", response_model=HealthOut, summary="Vivacité (sonde liveness)")
def health() -> HealthOut:
    return HealthOut(status="ok")


@router.get(
    "/health/ready",
    response_model=HealthOut,
    summary="Disponibilité : PostgreSQL et MinIO joignables (sonde readiness)",
    responses={503: {"model": ErrorOut, "description": "Une dépendance est injoignable"}},
)
def ready(services: ServicesDep) -> HealthOut | JSONResponse:
    try:
        services.check_ready()
    except Exception as exc:  # toute panne d'une dépendance rend le pod non prêt
        logger.warning("readiness check failed: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "dependency unavailable"},
        )
    return HealthOut(status="ok")


@router.get(
    "/metrics",
    response_class=Response,
    summary="Métriques Prometheus",
    responses={200: {"content": {"text/plain": {}}}},
)
def metrics(services: ServicesDep) -> Response:
    return Response(
        content=services.metrics.render(),
        media_type="text/plain; version=0.0.4; charset=utf-8",
    )
