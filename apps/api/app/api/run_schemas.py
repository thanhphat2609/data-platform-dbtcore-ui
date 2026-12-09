"""Request and response bodies of the runs API."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, model_validator
from sqlalchemy import select

from ..db.models import Environment, Job, Project, Run, RunTask
from ..runner.base import RunStatus
from .jobs import TaskIn


class RunIn(BaseModel):
    """What to run, and where.

    - A saved job: `job_id`, or `project` + `job` (names, handy in CI). Its steps and environment are used.
    - Ad hoc: `environment_id`, or `project` + `environment`, with `tasks`, `steps` or one `command`.
    """

    environment_id: str | None = None
    project: str | None = None
    environment: str | None = None
    job_id: str | None = None
    job: str | None = None
    command: list[str] | None = None
    steps: list[list[str]] | None = None
    tasks: list[TaskIn] | None = None
    max_parallel: int = 1
    trigger: Literal["api", "ui"] = "api"

    @model_validator(mode="after")
    def _one_target(self) -> "RunIn":
        targets = [
            bool(self.environment_id),
            bool(self.project and self.environment),
            bool(self.job_id),
            bool(self.project and self.job),
        ]
        if sum(targets) != 1:
            raise ValueError("Give one of: environment_id, project + environment, job_id, or project + job")
        given = [x is not None for x in (self.command, self.steps, self.tasks)]
        if (self.job_id or self.job) and any(given):
            raise ValueError("A job runs its own tasks: do not send command, steps or tasks with it")
        if sum(given) > 1:
            raise ValueError("Give one of command, steps or tasks")
        return self


class RunTaskOut(BaseModel):
    key: str
    command: list[str]
    depends_on: list[str]
    status: str  # pending, running, success, failed, upstream_failed, cancelled
    attempts: int
    retries: int
    exit_code: int | None
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None


class RunOut(BaseModel):
    id: str
    status: RunStatus
    project_id: str
    project_name: str
    environment_id: str
    environment_name: str
    job_id: str | None
    job_name: str | None
    command: list[str]
    steps: list[list[str]]
    tasks: list[RunTaskOut]
    max_parallel: int
    trigger: str
    triggered_by_run_id: str | None
    created_by: str | None  # the user or API token that started it (None: schedule, GitHub, upstream job)
    git_branch: str
    git_sha: str | None
    pull_request: int | None
    target_schema: str  # where dbt built: the environment's schema, or the pull request's own
    github_repo: str | None
    exit_code: int | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


def run_query():  # noqa: ANN202
    return (
        select(Run, Environment, Project, Job.name)
        .join(Environment, Run.environment_id == Environment.id)
        .join(Project, Environment.project_id == Project.id)
        .outerjoin(Job, Run.job_id == Job.id)
    )


def task_out(t: RunTask) -> RunTaskOut:
    return RunTaskOut(
        key=t.key,
        command=t.command,
        depends_on=t.depends_on,
        status=t.status,
        attempts=t.attempts,
        retries=t.retries,
        exit_code=t.exit_code,
        error=t.error,
        started_at=t.started_at,
        finished_at=t.finished_at,
    )


def run_out(run: Run, env: Environment, project: Project, job_name: str | None, tasks: list[RunTask]) -> RunOut:
    return RunOut(
        id=run.id,
        status=RunStatus(run.status),
        project_id=project.id,
        project_name=project.name,
        environment_id=env.id,
        environment_name=env.name,
        job_id=run.job_id,
        job_name=job_name,
        command=run.command,
        steps=run.steps or [run.command],
        tasks=[task_out(t) for t in tasks],
        max_parallel=run.max_parallel,
        trigger=run.trigger,
        triggered_by_run_id=run.triggered_by_run_id,
        created_by=run.created_by,
        git_branch=run.git_branch,
        git_sha=run.git_sha or run.requested_sha,
        pull_request=run.pull_request,
        target_schema=run.target_schema or env.target_schema,
        github_repo=run.github_repo,
        exit_code=run.exit_code,
        error=run.error,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )
