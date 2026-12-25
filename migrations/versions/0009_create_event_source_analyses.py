"""Create the event source analyses table."""

import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_source_analyses",
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("minute", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_count", sa.BigInteger(), nullable=False),
        sa.Column("score", sa.Double[float](), nullable=False),
        sa.Column("threshold", sa.Double[float](), nullable=False),
        sa.Column("is_anomaly", sa.Boolean(), nullable=False),
        sa.Column("model_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint(
            "source_id",
            "minute",
            name="pk_event_source_analyses",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["event_sources.source_id"],
            name="fk_event_source_analyses_source",
        ),
        sa.CheckConstraint(
            "isfinite(minute) AND minute = date_trunc('minute', minute, 'UTC')",
            name="ck_event_source_analyses_minute",
        ),
        sa.CheckConstraint(
            "event_count >= 0",
            name="ck_event_source_analyses_event_count",
        ),
        sa.CheckConstraint(
            "score BETWEEN 0 AND 1",
            name="ck_event_source_analyses_score",
        ),
        sa.CheckConstraint(
            "threshold BETWEEN 0 AND 1",
            name="ck_event_source_analyses_threshold",
        ),
        sa.CheckConstraint(
            "is_anomaly = (score >= threshold)",
            name="ck_event_source_analyses_result",
        ),
        sa.CheckConstraint(
            "model_hash ~ '^[0-9a-f]{64}$'",
            name="ck_event_source_analyses_model_hash",
        ),
    )


def downgrade() -> None:
    op.drop_table("event_source_analyses")
