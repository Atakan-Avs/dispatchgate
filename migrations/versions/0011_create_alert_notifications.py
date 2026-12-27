"""Create the alert notifications table."""

import sqlalchemy as sa
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "alert_notifications",
        sa.Column("notification_id", sa.Uuid(), primary_key=True),
        sa.Column("alert_id", sa.Uuid(), nullable=False),
        sa.Column("notification_type", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), server_default="pending", nullable=False),
        sa.Column(
            "attempt_count", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=True,
        ),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["alert_id"],
            ["event_source_alerts.alert_id"],
            name="fk_alert_notifications_alert",
        ),
        sa.UniqueConstraint(
            "alert_id",
            "notification_type",
            name="uq_alert_notifications_alert_type",
        ),
        sa.CheckConstraint(
            "notification_type IN ('opened', 'resolved')",
            name="ck_alert_notifications_type",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'delivered', 'failed')",
            name="ck_alert_notifications_status",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_alert_notifications_attempt_count",
        ),
        sa.CheckConstraint(
            "(status = 'pending') = (next_attempt_at IS NOT NULL)",
            name="ck_alert_notifications_next_attempt_at",
        ),
        sa.CheckConstraint(
            "(status = 'delivered') = (delivered_at IS NOT NULL)",
            name="ck_alert_notifications_delivered_at",
        ),
        sa.CheckConstraint(
            "(status = 'failed') = (failed_at IS NOT NULL)",
            name="ck_alert_notifications_failed_at",
        ),
    )

    op.create_index(
        "ix_alert_notifications_pending_next_attempt_at",
        "alert_notifications",
        ["next_attempt_at"],
        postgresql_where=sa.text("status = 'pending'"),
    )


def downgrade() -> None:
    op.drop_table("alert_notifications")
