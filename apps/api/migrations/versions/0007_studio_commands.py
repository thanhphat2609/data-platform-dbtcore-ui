"""Studio terminal: the dbt commands people run on their working copies

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

from app.db.models import UTCDateTime

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "studio_commands",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command", sa.JSON(), nullable=False),
        sa.Column("branch", sa.String(255), nullable=False),
        sa.Column("dev_schema", sa.String(128), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("exit_code", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("started_at", UTCDateTime(), nullable=False),
        sa.Column("finished_at", UTCDateTime(), nullable=True),
    )
    op.create_index("ix_studio_commands_project_id", "studio_commands", ["project_id"])
    op.create_index("ix_studio_commands_started_at", "studio_commands", ["started_at"])


def downgrade() -> None:
    op.drop_index("ix_studio_commands_started_at", "studio_commands")
    op.drop_index("ix_studio_commands_project_id", "studio_commands")
    op.drop_table("studio_commands")
