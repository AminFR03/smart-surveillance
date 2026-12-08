from prometheus_client import CollectorRegistry, Counter, Histogram, generate_latest

from alerts_api.application.ingest_alert import IngestOutcome


class Metrics:
    """Compteurs exposés sur GET /metrics. Un registre par application pour isoler les tests."""

    def __init__(self, registry: CollectorRegistry | None = None) -> None:
        self.registry = registry or CollectorRegistry()
        self.alerts_received = Counter(
            "alerts_received_total",
            "Alertes reçues et enregistrées",
            ["source"],
            registry=self.registry,
        )
        self.alerts_duplicate = Counter(
            "alerts_duplicate_total",
            "Alertes ignorées car leur event_id était déjà connu",
            ["source"],
            registry=self.registry,
        )
        self.alerts_rejected = Counter(
            "alerts_rejected_total",
            "Événements rejetés (JSON invalide, schéma ou règles métier non respectés)",
            ["source"],
            registry=self.registry,
        )
        self.alerts_by_type = Counter(
            "alerts_by_type_total",
            "Alertes enregistrées, par type d'événement et par gravité (tableau Grafana)",
            ["event_type", "severity"],
            registry=self.registry,
        )
        self.ingest_seconds = Histogram(
            "ingest_seconds",
            "Durée de traitement d'un événement d'alerte",
            ["source"],
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
            registry=self.registry,
        )

    def record_outcome(
        self,
        source: str,
        outcome: IngestOutcome,
        event_type: str | None = None,
        severity: str | None = None,
    ) -> None:
        if outcome is IngestOutcome.STORED:
            self.alerts_received.labels(source=source).inc()
            if event_type is not None and severity is not None:
                self.alerts_by_type.labels(event_type=event_type, severity=severity).inc()
        else:
            self.alerts_duplicate.labels(source=source).inc()

    def record_rejection(self, source: str) -> None:
        self.alerts_rejected.labels(source=source).inc()

    def render(self) -> bytes:
        return generate_latest(self.registry)
