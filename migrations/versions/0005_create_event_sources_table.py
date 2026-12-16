"""Create the event sources table."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "event_sources",
        sa.Column("source_id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.UniqueConstraint(
            "name",
            name="uq_event_sources_name",
        ),
        sa.CheckConstraint(
            "name ~ '^[a-z][a-z0-9_-]{0,99}$'",
            name="ck_event_sources_name",
        ),
    )


def downgrade() -> None:
    op.drop_table("event_sources")
