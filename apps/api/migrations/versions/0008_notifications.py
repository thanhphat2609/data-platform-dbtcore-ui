"""Notifications: channels, the jobs that report to them, and which outcomes

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

from app.db.models import UTCDateTime

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_channels",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False, unique=True),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("url_encrypted", sa.Text(), nullable=False, server_default=""),
        sa.Column("recipients", sa.JSON(), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
    )
    op.create_table(
        "job_notifications",
        sa.Column("job_id", sa.String(32), sa.ForeignKey("jobs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "channel_id",
            sa.String(32),
            sa.ForeignKey("notification_channels.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index("ix_job_notifications_channel_id", "job_notifications", ["channel_id"])
    with op.batch_alter_table("jobs") as batch:
        batch.add_column(sa.Column("notify_on", sa.JSON(), nullable=False, server_default="[]"))
    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("notified_at", UTCDateTime(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("notified_at")
    with op.batch_alter_table("jobs") as batch:
        batch.drop_column("notify_on")
    op.drop_index("ix_job_notifications_channel_id", "job_notifications")
    op.drop_table("job_notifications")
    op.drop_table("notification_channels")
