from datetime import UTC
from typing import Any
from uuid import UUID

from sqlalchemy import (
    Column,
    ColumnElement,
    DateTime,
    Engine,
    Float,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    Uuid,
    func,
    select,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, insert

from alerts_api.domain.alert import Alert, BoundingBox
from alerts_api.domain.ports import AlertPage, AlertQuery

metadata = MetaData()

# Doit rester identique à migrations/versions/0001_create_alerts.py.
alerts = Table(
    "alerts",
    metadata,
    Column("event_id", Uuid, primary_key=True),
    Column("site", String(63), nullable=False),
    Column("camera_id", String(63), nullable=False),
    Column("fog_node", String(63), nullable=False),
    Column("label", String(16), nullable=False),
    Column("confidence", Float, nullable=False),
    Column("bbox", ARRAY(Integer), nullable=False),
    Column("detected_at", DateTime(timezone=True), nullable=False),
    Column("received_at", DateTime(timezone=True), nullable=False),
    Column("photo_key", Text, nullable=False),
    Index("ix_alerts_detected_at", "detected_at"),
    Index("ix_alerts_site_camera_detected_at", "site", "camera_id", "detected_at"),
    Index("ix_alerts_label", "label"),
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
        conditions.append(alerts.c.camera_id == query.camera_id)
    if query.label is not None:
        conditions.append(alerts.c.label == query.label)
    if query.detected_from is not None:
        conditions.append(alerts.c.detected_at >= query.detected_from)
    if query.detected_to is not None:
        conditions.append(alerts.c.detected_at <= query.detected_to)
    return conditions


def _to_row(alert: Alert) -> dict[str, Any]:
    return {
        "event_id": alert.event_id,
        "site": alert.site,
        "camera_id": alert.camera_id,
        "fog_node": alert.fog_node,
        "label": alert.label,
        "confidence": alert.confidence,
        "bbox": alert.bbox.as_list(),
        "detected_at": alert.detected_at,
        "received_at": alert.received_at,
        "photo_key": alert.photo_key,
    }


def _to_alert(row: Any) -> Alert:
    return Alert(
        event_id=row["event_id"],
        site=row["site"],
        camera_id=row["camera_id"],
        fog_node=row["fog_node"],
        label=row["label"],
        confidence=row["confidence"],
        bbox=BoundingBox.from_list(row["bbox"]),
        detected_at=row["detected_at"].astimezone(UTC),
        received_at=row["received_at"].astimezone(UTC),
        photo_key=row["photo_key"],
    )
