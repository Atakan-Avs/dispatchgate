"""Add API key hashes to event sources."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "event_sources",
        sa.Column("api_key_hash", sa.Text(), nullable=True),
    )
    op.create_unique_constraint(
        "uq_event_sources_api_key_hash",
        "event_sources",
        ["api_key_hash"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "uq_event_sources_api_key_hash",
        "event_sources",
        type_="unique",
    )
    op.drop_column("event_sources", "api_key_hash")
