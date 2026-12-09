"""jobs, run steps and job link, API tokens

Revision ID: 0002
Revises: 0001
"""
import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("project_id", sa.String(32), sa.ForeignKey("projects.id"), nullable=False),
        sa.Column("environment_id", sa.String(32), sa.ForeignKey("environments.id"), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("steps", sa.JSON, nullable=False),
        sa.Column("schedule_cron", sa.String(100), nullable=True),
        sa.Column("schedule_timezone", sa.String(64), nullable=False),
        sa.Column("schedule_enabled", sa.Boolean, nullable=False),
        sa.Column("next_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("project_id", "name"),
    )
    op.create_index("ix_jobs_project_id", "jobs", ["project_id"])
    op.create_index("ix_jobs_environment_id", "jobs", ["environment_id"])
    op.create_index("ix_jobs_next_run_at", "jobs", ["next_run_at"])

    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("job_id", sa.String(32), nullable=True))
        batch.add_column(sa.Column("steps", sa.JSON, nullable=True))
        batch.create_foreign_key("fk_runs_job_id_jobs", "jobs", ["job_id"], ["id"])
        batch.create_index("ix_runs_job_id", ["job_id"])

    op.create_table(
        "api_tokens",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("prefix", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("api_tokens")
    with op.batch_alter_table("runs") as batch:
        batch.drop_index("ix_runs_job_id")
        batch.drop_constraint("fk_runs_job_id_jobs", type_="foreignkey")
        batch.drop_column("steps")
        batch.drop_column("job_id")
    op.drop_table("jobs")
