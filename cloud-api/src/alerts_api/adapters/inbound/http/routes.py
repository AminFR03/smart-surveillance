from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Path, Query, Response, status
from fastapi.responses import RedirectResponse

from alerts_api.adapters.inbound.alert_event import AlertEventIn, ingest_event
from alerts_api.adapters.inbound.http.dependencies import ServicesDep
from alerts_api.adapters.inbound.http.schemas import AlertListOut, AlertOut, ErrorOut, IngestOut
from alerts_api.application.ingest_alert import IngestOutcome
from alerts_api.application.list_alerts import MAX_PAGE_SIZE
from alerts_api.domain.alert import MAX_KEYFRAMES
from alerts_api.domain.ports import AlertQuery

router = APIRouter(prefix="/alerts", tags=["alerts"])

NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorOut, "description": "Alerte inconnue"}
}
MAX_KEYFRAME_INDEX = MAX_KEYFRAMES - 1


@router.get("", response_model=AlertListOut, summary="Lister les alertes, plus récentes d'abord")
def list_alerts(
    services: ServicesDep,
    site: str | None = None,
    camera_id: Annotated[str | None, Query(description="Alertes vues par cette caméra")] = None,
    event_type: str | None = None,
    severity: str | None = None,
    zone: str | None = None,
    min_score: Annotated[int | None, Query(ge=0, le=100)] = None,
    detected_from: Annotated[datetime | None, Query(alias="from")] = None,
    detected_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AlertListOut:
    query = AlertQuery(
        site=site,
        camera_id=camera_id,
        event_type=event_type,
        severity=severity,
        zone=zone,
        min_score=min_score,
        detected_from=_as_utc(detected_from),
        detected_to=_as_utc(detected_to),
        limit=limit,
        offset=offset,
    )
    page = services.list_alerts(query)
    return AlertListOut(
        items=[AlertOut.from_alert(alert) for alert in page.items],
        total=page.total,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=IngestOut,
    status_code=status.HTTP_201_CREATED,
    summary="Recevoir un événement (même corps que le message MQTT)",
    responses={200: {"model": IngestOut, "description": "event_id déjà reçu, ignoré"}},
)
def create_alert(event: AlertEventIn, services: ServicesDep, response: Response) -> IngestOut:
    result = ingest_event(event, services.ingest, services.metrics, source="http")
    if result.outcome is IngestOutcome.DUPLICATE:
        response.status_code = status.HTTP_200_OK
    return IngestOut(event_id=result.event_id, status=result.outcome.value)


@router.get("/{event_id}", response_model=AlertOut, responses=NOT_FOUND, summary="Une alerte")
def get_alert(event_id: UUID, services: ServicesDep) -> AlertOut:
    return AlertOut.from_alert(services.get_alert(event_id))


@router.get(
    "/{event_id}/keyframes/{index}",
    response_class=Response,
    summary="Une image clé JPEG de l'alerte (index à partir de 0)",
    responses={
        404: {"model": ErrorOut, "description": "Alerte ou image clé inconnue"},
        200: {"content": {"image/jpeg": {}}, "description": "Image (stockage sans lien)"},
        307: {"description": "Redirection vers un lien MinIO de courte durée"},
    },
)
def get_alert_keyframe(
    event_id: UUID,
    index: Annotated[int, Path(ge=0, le=MAX_KEYFRAME_INDEX)],
    services: ServicesDep,
) -> Response:
    image = services.get_keyframe(event_id, index)
    if image.url is not None:
        return RedirectResponse(image.url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    return Response(content=image.content, media_type="image/jpeg")


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
