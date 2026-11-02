"""create alerts table

Revision ID: 0001
Revises:
Create Date: 2026-11-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "alerts",
        sa.Column("event_id", sa.Uuid(), primary_key=True),
        sa.Column("site", sa.String(63), nullable=False),
        sa.Column("camera_id", sa.String(63), nullable=False),
        sa.Column("fog_node", sa.String(63), nullable=False),
        sa.Column("label", sa.String(16), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("bbox", postgresql.ARRAY(sa.Integer()), nullable=False),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("photo_key", sa.Text(), nullable=False),
    )
    op.create_index("ix_alerts_detected_at", "alerts", ["detected_at"])
    op.create_index(
        "ix_alerts_site_camera_detected_at", "alerts", ["site", "camera_id", "detected_at"]
    )
    op.create_index("ix_alerts_label", "alerts", ["label"])


def downgrade() -> None:
    op.drop_table("alerts")
