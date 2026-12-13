"""Add delivery failure details."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "event_deliveries",
        sa.Column("last_error", sa.Text(), nullable=True),
    )
    op.add_column(
        "event_deliveries",
        sa.Column("last_http_status", sa.Integer(), nullable=True),
    )
    op.add_column(
        "event_deliveries",
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("event_deliveries", "failed_at")
    op.drop_column("event_deliveries", "last_http_status")
    op.drop_column("event_deliveries", "last_error")
