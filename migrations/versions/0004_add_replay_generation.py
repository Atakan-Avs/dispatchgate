"""Add replay generation to event deliveries."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "event_deliveries",
        sa.Column(
            "replay_generation",
            sa.BigInteger(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_event_deliveries_replay_generation",
        "event_deliveries",
        "replay_generation >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_event_deliveries_replay_generation",
        "event_deliveries",
        type_="check",
    )
    op.drop_column("event_deliveries", "replay_generation")
