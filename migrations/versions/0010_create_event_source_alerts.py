"""Create the event source alerts table."""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_source_alerts",
        sa.Column("alert_id", sa.Uuid(), primary_key=True),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_anomaly_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["event_sources.source_id"],
            name="fk_event_source_alerts_source",
        ),
        sa.CheckConstraint(
            "isfinite(started_at) AND isfinite(last_anomaly_at) "
            "AND (resolved_at IS NULL OR isfinite(resolved_at))",
            name="ck_event_source_alerts_finite",
        ),
        sa.CheckConstraint(
            "last_anomaly_at >= started_at",
            name="ck_event_source_alerts_anomaly_time",
        ),
        sa.CheckConstraint(
            "resolved_at IS NULL OR resolved_at > last_anomaly_at",
            name="ck_event_source_alerts_resolved_time",
        ),
    )

    op.create_index(
        "uq_event_source_alerts_open",
        "event_source_alerts",
        ["source_id"],
        unique=True,
        postgresql_where=sa.text("resolved_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("event_source_alerts")
