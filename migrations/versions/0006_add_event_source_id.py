"""Associate events with their sources."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "events",
        sa.Column("source_id", sa.Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_events_source_id",
        "events",
        "event_sources",
        ["source_id"],
        ["source_id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_events_source_id",
        "events",
        type_="foreignkey",
    )
    op.drop_column("events", "source_id")
