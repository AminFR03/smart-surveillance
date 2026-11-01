from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Query, Response, status
from fastapi.responses import RedirectResponse

from alerts_api.adapters.inbound.alert_event import AlertEventIn, ingest_event
from alerts_api.adapters.inbound.http.dependencies import ServicesDep
from alerts_api.adapters.inbound.http.schemas import AlertListOut, AlertOut, ErrorOut, IngestOut
from alerts_api.application.ingest_alert import IngestOutcome
from alerts_api.application.list_alerts import MAX_PAGE_SIZE
from alerts_api.domain.ports import AlertQuery

router = APIRouter(prefix="/alerts", tags=["alerts"])

NOT_FOUND: dict[int | str, dict[str, Any]] = {
    404: {"model": ErrorOut, "description": "Alerte inconnue"}
}


@router.get("", response_model=AlertListOut, summary="Lister les alertes, plus récentes d'abord")
def list_alerts(
    services: ServicesDep,
    site: str | None = None,
    camera_id: str | None = None,
    label: str | None = None,
    detected_from: Annotated[datetime | None, Query(alias="from")] = None,
    detected_to: Annotated[datetime | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> AlertListOut:
    query = AlertQuery(
        site=site,
        camera_id=camera_id,
        label=label,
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
    "/{event_id}/photo",
    response_class=Response,
    summary="La photo JPEG de l'alerte",
    responses={
        **NOT_FOUND,
        200: {"content": {"image/jpeg": {}}, "description": "Photo (stockage sans lien)"},
        307: {"description": "Redirection vers un lien MinIO de courte durée"},
    },
)
def get_alert_photo(event_id: UUID, services: ServicesDep) -> Response:
    photo = services.get_photo(event_id)
    if photo.url is not None:
        return RedirectResponse(photo.url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
    return Response(content=photo.content, media_type="image/jpeg")


def _as_utc(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)
