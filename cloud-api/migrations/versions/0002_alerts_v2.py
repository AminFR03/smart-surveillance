"""alerts v2: hub alerts (event_type, severity, score, reasons, keyframes)

Les alertes v1 (une détection par caméra) ne se convertissent pas en alertes v2 : la table v1
est renommée `alerts_v1` (aucune donnée perdue) et une nouvelle table `alerts` est créée.

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-11
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

V1_INDEXES = ("ix_alerts_detected_at", "ix_alerts_site_camera_detected_at", "ix_alerts_label")


def upgrade() -> None:
    # Les noms d'index et de contrainte sont globaux dans PostgreSQL : on libère ceux de v1.
    op.rename_table("alerts", "alerts_v1")
    op.execute("ALTER TABLE alerts_v1 RENAME CONSTRAINT alerts_pkey TO alerts_v1_pkey")
    for name in V1_INDEXES:
        op.execute(f"ALTER INDEX {name} RENAME TO {name.replace('ix_alerts_', 'ix_alerts_v1_')}")

    op.create_table(
        "alerts",
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("site", sa.String(63), nullable=False),
        sa.Column("hub_node", sa.String(63), nullable=False),
        sa.Column("event_type", sa.String(16), nullable=False),
        sa.Column("severity", sa.String(8), nullable=False),
        sa.Column("score", sa.SmallInteger(), nullable=False),
        sa.Column("reasons", postgresql.ARRAY(sa.String(32)), nullable=False),
        sa.Column("cameras", postgresql.ARRAY(sa.String(63)), nullable=False),
        sa.Column("track_ids", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("zone", sa.String(63), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("keyframe_keys", postgresql.ARRAY(sa.Text()), nullable=False),
        sa.Column("clip_available", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_alerts_detected_at", "alerts", ["detected_at"])
    op.create_index("ix_alerts_site_detected_at", "alerts", ["site", "detected_at"])
    op.create_index("ix_alerts_event_type_severity", "alerts", ["event_type", "severity"])
    op.create_index("ix_alerts_cameras", "alerts", ["cameras"], postgresql_using="gin")


def downgrade() -> None:
    op.drop_table("alerts")
    for name in V1_INDEXES:
        op.execute(f"ALTER INDEX {name.replace('ix_alerts_', 'ix_alerts_v1_')} RENAME TO {name}")
    op.execute("ALTER TABLE alerts_v1 RENAME CONSTRAINT alerts_v1_pkey TO alerts_pkey")
    op.rename_table("alerts_v1", "alerts")
