from collections.abc import Callable
from dataclasses import dataclass

from alerts_api.application.get_alert import GetAlert, GetAlertPhoto
from alerts_api.application.ingest_alert import IngestAlert
from alerts_api.application.list_alerts import ListAlerts
from alerts_api.domain.ports import AlertRepository, Clock, PhotoStorage
from alerts_api.metrics import Metrics


def _always_ready() -> None:
    return None


@dataclass(frozen=True)
class Services:
    """Cas d'usage déjà câblés à leurs adaptateurs ; seule dépendance des adaptateurs entrants."""

    ingest: IngestAlert
    list_alerts: ListAlerts
    get_alert: GetAlert
    get_photo: GetAlertPhoto
    metrics: Metrics
    check_ready: Callable[[], None] = _always_ready

    @classmethod
    def build(
        cls,
        repository: AlertRepository,
        photos: PhotoStorage,
        clock: Clock,
        metrics: Metrics | None = None,
        check_ready: Callable[[], None] = _always_ready,
    ) -> "Services":
        return cls(
            ingest=IngestAlert(repository, photos, clock),
            list_alerts=ListAlerts(repository),
            get_alert=GetAlert(repository),
            get_photo=GetAlertPhoto(repository, photos),
            metrics=metrics or Metrics(),
            check_ready=check_ready,
        )
