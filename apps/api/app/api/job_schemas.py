"""Jobs API shapes: what is sent to create or change a job, and what is returned."""

from datetime import datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Environment, Job, Project, Run
from ..jobs.dependencies import upstreams_of
from ..notifications.store import channels_of
from ..runner.base import RunStatus


class TaskIn(BaseModel):
    key: str
    command: list[str]
    depends_on: list[str] = []
    retries: int = 0
    retry_delay_seconds: int = 30


class JobIn(BaseModel):
    name: str
    environment_id: str
    tasks: list[TaskIn] | None = None
    steps: list[list[str]] | None = None  # older form: commands run one after another
    max_parallel: int = 2
    run_after: list[str] = []  # job ids
    schedule_cron: str | None = None
    schedule_timezone: str = "UTC"
    schedule_enabled: bool = False
    run_on_pull_request: bool = False
    run_on_merge: bool = False
    notify_on: list[str] = []  # failed, success, cancelled
    notify_channel_ids: list[str] = []


class JobPatch(BaseModel):
    name: str | None = None
    environment_id: str | None = None
    tasks: list[TaskIn] | None = None
    steps: list[list[str]] | None = None
    max_parallel: int | None = None
    run_after: list[str] | None = None
    schedule_cron: str | None = None  # "" removes the schedule
    schedule_timezone: str | None = None
    schedule_enabled: bool | None = None
    run_on_pull_request: bool | None = None
    run_on_merge: bool | None = None
    notify_on: list[str] | None = None
    notify_channel_ids: list[str] | None = None


class LastRun(BaseModel):
    id: str
    status: RunStatus
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


class JobOut(BaseModel):
    id: str
    name: str
    project_id: str
    project_name: str
    environment_id: str
    environment_name: str
    tasks: list[TaskIn]
    steps: list[list[str]]
    max_parallel: int
    run_after: list[str]
    schedule_cron: str | None
    schedule_timezone: str
    schedule_enabled: bool
    next_run_at: datetime | None
    run_on_pull_request: bool
    run_on_merge: bool
    notify_on: list[str]
    notify_channel_ids: list[str]
    git_branch: str
    last_run: LastRun | None
    created_at: datetime
    updated_at: datetime


def job_out(s: Session, job: Job) -> JobOut:
    env = s.get(Environment, job.environment_id)
    project = s.get(Project, job.project_id)
    last = s.scalars(select(Run).where(Run.job_id == job.id).order_by(Run.created_at.desc()).limit(1)).first()
    return JobOut(
        id=job.id,
        name=job.name,
        project_id=project.id,
        project_name=project.name,
        environment_id=env.id,
        environment_name=env.name,
        tasks=[TaskIn(**task) for task in job.tasks],
        steps=job.steps,
        max_parallel=job.max_parallel,
        run_after=upstreams_of(s, [job.id])[job.id],
        schedule_cron=job.schedule_cron,
        schedule_timezone=job.schedule_timezone,
        schedule_enabled=job.schedule_enabled,
        next_run_at=job.next_run_at,
        run_on_pull_request=job.run_on_pull_request,
        run_on_merge=job.run_on_merge,
        notify_on=list(job.notify_on or []),
        notify_channel_ids=channels_of(s, job.id),
        git_branch=env.git_branch,
        last_run=LastRun(
            id=last.id,
            status=RunStatus(last.status),
            created_at=last.created_at,
            started_at=last.started_at,
            finished_at=last.finished_at,
        )
        if last
        else None,
        created_at=job.created_at,
        updated_at=job.updated_at,
    )
