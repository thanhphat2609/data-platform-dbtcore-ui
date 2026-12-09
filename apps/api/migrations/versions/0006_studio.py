"""Studio workspaces: one per person and project (branch, dev environment, dev schema)

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

from app.db.models import UTCDateTime

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "studio_workspaces",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("user_id", sa.String(32), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column(
            "environment_id", sa.String(32), sa.ForeignKey("environments.id", ondelete="SET NULL"), nullable=True
        ),
        sa.Column("branch", sa.String(255), nullable=False),
        sa.Column("base_branch", sa.String(255), nullable=False),
        sa.Column("dev_schema", sa.String(128), nullable=False),
        sa.Column("created_at", UTCDateTime(), nullable=False),
        sa.Column("updated_at", UTCDateTime(), nullable=False),
        sa.UniqueConstraint("user_id", "project_id", name="uq_studio_user_project"),
    )
    op.create_index("ix_studio_workspaces_project_id", "studio_workspaces", ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_studio_workspaces_project_id", "studio_workspaces")
    op.drop_table("studio_workspaces")
