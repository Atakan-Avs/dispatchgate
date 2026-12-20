"""Create the event delivery attempts table."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_delivery_attempts",
        sa.Column("event_id", sa.Uuid(), nullable=False),
        sa.Column("destination", sa.Text(), nullable=False),
        sa.Column("replay_generation", sa.BigInteger(), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("duration_ms", sa.BigInteger(), nullable=False),
        sa.Column("is_successful", sa.Boolean(), nullable=False),
        sa.Column("http_status", sa.Integer(), nullable=True),
        sa.Column("error_type", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint(
            "event_id",
            "destination",
            "replay_generation",
            "attempt_count",
            name="pk_event_delivery_attempts",
        ),
        sa.ForeignKeyConstraint(
            ["event_id", "destination"],
            ["event_deliveries.event_id", "event_deliveries.destination"],
            name="fk_event_delivery_attempts_delivery",
        ),
        sa.CheckConstraint(
            "attempt_count > 0",
            name="ck_event_delivery_attempts_count",
        ),
        sa.CheckConstraint(
            "replay_generation >= 0",
            name="ck_event_delivery_attempts_generation",
        ),
        sa.CheckConstraint(
            "duration_ms >= 0",
            name="ck_event_delivery_attempts_duration",
        ),
        sa.CheckConstraint(
            "http_status BETWEEN 100 AND 999",
            name="ck_event_delivery_attempts_http_status",
        ),
        sa.CheckConstraint(
            "(is_successful AND error_type IS NULL "
            "AND http_status IS NOT NULL "
            "AND http_status BETWEEN 200 AND 299) "
            "OR (NOT is_successful AND error_type IS NOT NULL)",
            name="ck_event_delivery_attempts_result",
        ),
    )


def downgrade() -> None:
    op.drop_table("event_delivery_attempts")
