"""What runs: jobs (task DAGs) and the dependencies between them, runs and their tasks."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, UTCDateTime, utcnow


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (UniqueConstraint("project_id", "name"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    environment_id: Mapped[str] = mapped_column(ForeignKey("environments.id"), index=True)
    name: Mapped[str] = mapped_column(String(64))
    steps: Mapped[list[list[str]]] = mapped_column(JSON)  # tasks' commands in order (older clients)
    # [{key, command, depends_on, retries, retry_delay_seconds}], see app/jobs/dag.py
    tasks: Mapped[list[dict]] = mapped_column(JSON)
    max_parallel: Mapped[int] = mapped_column(Integer, default=2)  # tasks run at the same time
    # Upstream jobs must have succeeded after this moment to start the job again ("run after").
    deps_since: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    schedule_cron: Mapped[str | None] = mapped_column(String(100), nullable=True)
    schedule_timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    schedule_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    # GitHub App triggers: on pull requests into the environment's branch, and on pushes to it.
    run_on_pull_request: Mapped[bool] = mapped_column(Boolean, default=False)
    run_on_merge: Mapped[bool] = mapped_column(Boolean, default=False)
    # Run outcomes reported to the job's notification channels: failed, success, cancelled.
    notify_on: Mapped[list[str]] = mapped_column(JSON, default=list)
    # When the scheduler should next start it; NULL when not scheduled. Claimed atomically.
    next_run_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow)


class JobDependency(Base):
    __tablename__ = "job_dependencies"

    job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), primary_key=True)
    upstream_job_id: Mapped[str] = mapped_column(ForeignKey("jobs.id"), primary_key=True, index=True)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    environment_id: Mapped[str] = mapped_column(ForeignKey("environments.id"), index=True)
    job_id: Mapped[str | None] = mapped_column(ForeignKey("jobs.id"), nullable=True, index=True)
    command: Mapped[list[str]] = mapped_column(JSON)  # the first step (kept for older clients)
    steps: Mapped[list[list[str]] | None] = mapped_column(JSON, nullable=True)  # NULL on runs before 0002
    status: Mapped[str] = mapped_column(String(20), index=True)
    # "api", "ui", "schedule", "pull_request", "merge" or "dependency"
    trigger: Mapped[str] = mapped_column(String(20))
    created_by: Mapped[str | None] = mapped_column(String(200), nullable=True)  # who started it (user or token)
    triggered_by_run_id: Mapped[str | None] = mapped_column(String(32), nullable=True)  # upstream run
    max_parallel: Mapped[int] = mapped_column(Integer, default=1)
    git_branch: Mapped[str] = mapped_column(String(200))  # as configured when the run started
    git_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)  # what was checked out
    # GitHub-triggered runs check out this commit (not the branch tip) ...
    requested_sha: Mapped[str | None] = mapped_column(String(64), nullable=True)
    pull_request: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # ... pull request runs build into their own schema ...
    target_schema: Mapped[str | None] = mapped_column(String(200), nullable=True)
    # ... and report to a check run on the commit.
    github_repo: Mapped[str | None] = mapped_column(String(200), nullable=True)  # owner/name
    github_check_run_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime(), default=utcnow, index=True)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    # When its outcome was claimed for notifications (once, even with several API processes).
    notified_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)


class RunTask(Base):
    __tablename__ = "run_tasks"
    __table_args__ = (UniqueConstraint("run_id", "key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    key: Mapped[str] = mapped_column(String(40))
    command: Mapped[list[str]] = mapped_column(JSON)
    depends_on: Mapped[list[str]] = mapped_column(JSON)
    retries: Mapped[int] = mapped_column(Integer, default=0)
    retry_delay_seconds: Mapped[int] = mapped_column(Integer, default=30)
    # pending, running, success, failed, upstream_failed or cancelled
    status: Mapped[str] = mapped_column(String(20), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    exit_code: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime(), nullable=True)
