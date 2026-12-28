"""Add indexes for event listing and source traffic."""

from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "ix_events_received_at_event_id",
        "events",
        ["received_at", "event_id"],
    )
    op.create_index(
        "ix_events_source_id_received_at",
        "events",
        ["source_id", "received_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_events_source_id_received_at", "events")
    op.drop_index("ix_events_received_at_event_id", "events")
