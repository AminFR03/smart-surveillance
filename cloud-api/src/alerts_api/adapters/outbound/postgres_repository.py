from datetime import UTC
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Boolean,
    Column,
    ColumnElement,
    DateTime,
    Engine,
    Index,
    Integer,
    MetaData,
    SmallInteger,
    String,
    Table,
    Text,
    Uuid,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, insert

from alerts_api.domain.alert import Alert
from alerts_api.domain.ports import AlertPage, AlertQuery

metadata = MetaData()

# Doit rester identique à migrations/versions/0002_alerts_v2.py (vérifié par les tests
# d'intégration, qui créent la table avec Alembic).
alerts = Table(
    "alerts",
    metadata,
    Column("event_id", Uuid, primary_key=True),
    Column("site", String(63), nullable=False),
    Column("hub_node", String(63), nullable=False),
    Column("event_type", String(16), nullable=False),
    Column("severity", String(8), nullable=False),
    Column("score", SmallInteger, nullable=False),
    Column("reasons", ARRAY(String(32)), nullable=False),
    Column("cameras", ARRAY(String(63)), nullable=False),
    Column("track_ids", ARRAY(Integer), nullable=False),
    Column("zone", String(63), nullable=True),
    Column("detected_at", DateTime(timezone=True), nullable=False),
    Column("received_at", DateTime(timezone=True), nullable=False),
    Column("keyframe_keys", ARRAY(Text), nullable=False),
    Column("clip_available", Boolean, nullable=False),
    Index("ix_alerts_detected_at", "detected_at"),
    Index("ix_alerts_site_detected_at", "site", "detected_at"),
    Index("ix_alerts_event_type_severity", "event_type", "severity"),
    Index("ix_alerts_cameras", "cameras", postgresql_using="gin"),
)


class PostgresAlertRepository:
    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def add(self, alert: Alert) -> bool:
        statement = (
            insert(alerts)
            .values(_to_row(alert))
            .on_conflict_do_nothing(index_elements=[alerts.c.event_id])
            .returning(alerts.c.event_id)
        )
        with self._engine.begin() as connection:
            return connection.execute(statement).first() is not None

    def exists(self, event_id: UUID) -> bool:
        statement = select(alerts.c.event_id).where(alerts.c.event_id == event_id)
        with self._engine.connect() as connection:
            return connection.execute(statement).first() is not None

    def get(self, event_id: UUID) -> Alert | None:
        with self._engine.connect() as connection:
            row = connection.execute(select(alerts).where(alerts.c.event_id == event_id)).first()
        return _to_alert(row._mapping) if row else None

    def search(self, query: AlertQuery) -> AlertPage:
        conditions = _conditions(query)
        items_statement = (
            select(alerts)
            .where(*conditions)
            .order_by(alerts.c.detected_at.desc(), alerts.c.event_id.desc())
            .limit(query.limit)
            .offset(query.offset)
        )
        count_statement = select(func.count()).select_from(alerts).where(*conditions)
        with self._engine.connect() as connection:
            rows = connection.execute(items_statement).all()
            total = connection.execute(count_statement).scalar_one()
        return AlertPage(items=[_to_alert(row._mapping) for row in rows], total=total)

    def ping(self) -> None:
        with self._engine.connect() as connection:
            connection.execute(text("SELECT 1"))


def _conditions(query: AlertQuery) -> list[ColumnElement[bool]]:
    conditions: list[ColumnElement[bool]] = []
    if query.site is not None:
        conditions.append(alerts.c.site == query.site)
    if query.camera_id is not None:
        conditions.append(alerts.c.cameras.contains([query.camera_id]))
    if query.event_type is not None:
        conditions.append(alerts.c.event_type == query.event_type)
    if query.severity is not None:
        conditions.append(alerts.c.severity == query.severity)
    if query.zone is not None:
        conditions.append(alerts.c.zone == query.zone)
    if query.min_score is not None:
        conditions.append(alerts.c.score >= query.min_score)
    if query.detected_from is not None:
        conditions.append(alerts.c.detected_at >= query.detected_from)
    if query.detected_to is not None:
        conditions.append(alerts.c.detected_at <= query.detected_to)
    return conditions


def _to_row(alert: Alert) -> dict[str, Any]:
    return {
        "event_id": alert.event_id,
        "site": alert.site,
        "hub_node": alert.hub_node,
        "event_type": alert.event_type,
        "severity": alert.severity,
        "score": alert.score,
        "reasons": list(alert.reasons),
        "cameras": list(alert.cameras),
        "track_ids": list(alert.track_ids),
        "zone": alert.zone,
        "detected_at": alert.detected_at,
        "received_at": alert.received_at,
        "keyframe_keys": list(alert.keyframe_keys),
        "clip_available": alert.clip_available,
    }


def _to_alert(row: Any) -> Alert:
    return Alert(
        event_id=row["event_id"],
        site=row["site"],
        hub_node=row["hub_node"],
        event_type=row["event_type"],
        severity=row["severity"],
        score=row["score"],
        reasons=tuple(row["reasons"]),
        cameras=tuple(row["cameras"]),
        track_ids=tuple(row["track_ids"]),
        zone=row["zone"],
        detected_at=row["detected_at"].astimezone(UTC),
        received_at=row["received_at"].astimezone(UTC),
        keyframe_keys=tuple(row["keyframe_keys"]),
        clip_available=row["clip_available"],
    )
