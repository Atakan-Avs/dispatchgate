"""Create the event source rejections table."""

import sqlalchemy as sa
from alembic import op

revision = "0013"
down_revision = "0012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_source_rejections",
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("minute", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rejected_count", sa.BigInteger(), nullable=False),
        sa.PrimaryKeyConstraint(
            "source_id",
            "minute",
            name="pk_event_source_rejections",
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["event_sources.source_id"],
            name="fk_event_source_rejections_source",
        ),
        sa.CheckConstraint(
            "isfinite(minute) AND minute = date_trunc('minute', minute, 'UTC')",
            name="ck_event_source_rejections_minute",
        ),
        sa.CheckConstraint(
            "rejected_count > 0",
            name="ck_event_source_rejections_count",
        ),
    )


def downgrade() -> None:
    op.drop_table("event_source_rejections")
