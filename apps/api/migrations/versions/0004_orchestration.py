"""task DAGs in jobs, per-task run state, dependencies between jobs

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

from app.db.models import UTCDateTime

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def _chain(steps: list[list[str]]) -> list[dict]:
    """Linear steps as a chain of tasks (a frozen copy of app.jobs.dag.tasks_from_steps)."""
    tasks: list[dict] = []
    used: dict[str, int] = {}
    for step in steps:
        base = step[0] if step and step[0].isalnum() else "step"
        used[base] = used.get(base, 0) + 1
        key = base if used[base] == 1 else f"{base}-{used[base]}"
        deps = [tasks[-1]["key"]] if tasks else []
        tasks.append({"key": key, "command": step, "depends_on": deps, "retries": 0, "retry_delay_seconds": 30})
    return tasks


def upgrade() -> None:
    with op.batch_alter_table("jobs") as batch:
        batch.add_column(sa.Column("tasks", sa.JSON, nullable=True))
        batch.add_column(sa.Column("max_parallel", sa.Integer, nullable=False, server_default="2"))
        batch.add_column(sa.Column("deps_since", UTCDateTime(), nullable=True))
    jobs = sa.table(
        "jobs",
        sa.column("id", sa.String),
        sa.column("steps", sa.JSON),
        sa.column("tasks", sa.JSON),
        sa.column("created_at", UTCDateTime()),
        sa.column("deps_since", UTCDateTime()),
    )
    bind = op.get_bind()
    for job_id, steps, created in bind.execute(sa.select(jobs.c.id, jobs.c.steps, jobs.c.created_at)).all():
        bind.execute(
            jobs.update().where(jobs.c.id == job_id).values(tasks=_chain(steps or [["build"]]), deps_since=created)
        )
    with op.batch_alter_table("jobs") as batch:
        batch.alter_column("tasks", existing_type=sa.JSON, nullable=False)
        batch.alter_column("deps_since", existing_type=UTCDateTime(), nullable=False)

    with op.batch_alter_table("runs") as batch:
        batch.add_column(sa.Column("triggered_by_run_id", sa.String(32), nullable=True))
        batch.add_column(sa.Column("max_parallel", sa.Integer, nullable=False, server_default="1"))

    op.create_table(
        "job_dependencies",
        sa.Column("job_id", sa.String(32), sa.ForeignKey("jobs.id"), primary_key=True),
        sa.Column("upstream_job_id", sa.String(32), sa.ForeignKey("jobs.id"), primary_key=True),
    )
    op.create_index("ix_job_dependencies_upstream_job_id", "job_dependencies", ["upstream_job_id"])
    op.create_table(
        "run_tasks",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("run_id", sa.String(32), sa.ForeignKey("runs.id"), nullable=False),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("key", sa.String(40), nullable=False),
        sa.Column("command", sa.JSON, nullable=False),
        sa.Column("depends_on", sa.JSON, nullable=False),
        sa.Column("retries", sa.Integer, nullable=False, server_default="0"),
        sa.Column("retry_delay_seconds", sa.Integer, nullable=False, server_default="30"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer, nullable=False, server_default="0"),
        sa.Column("exit_code", sa.Integer, nullable=True),
        sa.Column("error", sa.Text, nullable=True),
        sa.Column("started_at", UTCDateTime(), nullable=True),
        sa.Column("finished_at", UTCDateTime(), nullable=True),
        sa.UniqueConstraint("run_id", "key"),
    )
    op.create_index("ix_run_tasks_run_id", "run_tasks", ["run_id"])


def downgrade() -> None:
    op.drop_index("ix_run_tasks_run_id", "run_tasks")
    op.drop_table("run_tasks")
    op.drop_index("ix_job_dependencies_upstream_job_id", "job_dependencies")
    op.drop_table("job_dependencies")
    with op.batch_alter_table("runs") as batch:
        batch.drop_column("max_parallel")
        batch.drop_column("triggered_by_run_id")
    with op.batch_alter_table("jobs") as batch:
        batch.drop_column("deps_since")
        batch.drop_column("max_parallel")
        batch.drop_column("tasks")
