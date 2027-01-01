"""Create the webhook destinations table."""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "webhook_destinations",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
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
        sa.PrimaryKeyConstraint("name", name="pk_webhook_destinations"),
        sa.CheckConstraint(
            "name ~ '^[a-z][a-z0-9_-]{0,99}$'",
            name="ck_webhook_destinations_name",
        ),
    )


def downgrade() -> None:
    op.drop_table("webhook_destinations")
