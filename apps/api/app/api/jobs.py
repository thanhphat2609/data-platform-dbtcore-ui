"""Jobs: saved dbt tasks for one environment, started on a schedule, by GitHub, or after other jobs.

Tasks form a DAG (``depends_on``), see app/jobs/dag.py; ``steps`` is still accepted and becomes
a chain. ``run_after`` lists jobs of the same project that must succeed first (app/jobs/dependencies.py).

Start a job with POST /api/v1/runs and {"job_id": ...} (or {"project": ..., "job": ...}).
With the GitHub App, a job can also run on pull requests into its environment's branch and on
pushes (merges) to it: see app/github/webhooks.py.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import current
from ..db.models import Environment, Job, Project, Run
from ..jobs.dag import MAX_PARALLEL, check_tasks, steps_of, tasks_from_steps
from ..jobs.dependencies import forget_job, set_upstreams, upstreams_of
from ..jobs.schedule import check_cron, check_timezone, next_fire
from ..runner.base import RunStatus
from ..runs.create import check_steps
from ..users.principal import Principal
from ..validation import check_project_name
from .deps import get_session, new_id, not_found, unprocessable

router = APIRouter(prefix="/api/v1", tags=["jobs"])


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
    git_branch: str
    last_run: LastRun | None
    created_at: datetime
    updated_at: datetime


def _now() -> datetime:
    return datetime.now(UTC)


def _tasks(tasks: list[TaskIn] | None, steps: list[list[str]] | None) -> list[dict]:
    if (tasks is None) == (steps is None):
        raise ValueError("Give tasks or steps")
    return check_tasks([t.model_dump() for t in tasks]) if tasks is not None else tasks_from_steps(check_steps(steps))


def _parallel(value: int) -> int:
    if not 1 <= value <= MAX_PARALLEL:
        raise ValueError(f"Parallel tasks must be 1 to {MAX_PARALLEL}")
    return value


def _out(s: Session, job: Job) -> JobOut:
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


def _reschedule(job: Job) -> None:
    job.next_run_at = (
        next_fire(job.schedule_cron, job.schedule_timezone, _now())
        if job.schedule_enabled and job.schedule_cron
        else None
    )


def _commit(s: Session) -> None:
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "A job with this name already exists in the project") from None


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(
    project_id: str | None = None, s: Session = Depends(get_session), who: Principal = Depends(current)
) -> list[JobOut]:
    q = select(Job).order_by(Job.name)
    if who.project_id:
        q = q.where(Job.project_id == who.project_id)
    if project_id:
        q = q.where(Job.project_id == project_id)
    return [_out(s, j) for j in s.scalars(q)]


@router.post("/jobs", response_model=JobOut, status_code=201)
def create_job(body: JobIn, s: Session = Depends(get_session)) -> JobOut:
    env = s.get(Environment, body.environment_id)
    if env is None:
        raise unprocessable(ValueError("Environment not found"))
    try:
        tasks = _tasks(body.tasks, body.steps)
        job = Job(
            id=new_id(),
            project_id=env.project_id,
            environment_id=env.id,
            name=check_project_name(body.name),
            tasks=tasks,
            steps=steps_of(tasks),
            max_parallel=_parallel(body.max_parallel),
            schedule_cron=check_cron(body.schedule_cron) if body.schedule_cron else None,
            schedule_timezone=check_timezone(body.schedule_timezone),
            schedule_enabled=body.schedule_enabled,
            run_on_pull_request=body.run_on_pull_request,
            run_on_merge=body.run_on_merge,
        )
        if job.schedule_enabled and not job.schedule_cron:
            raise ValueError("Set a schedule before enabling it")
        s.add(job)
        s.flush()
        set_upstreams(s, job, body.run_after)
    except ValueError as exc:
        s.rollback()
        raise unprocessable(exc) from None
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, "A job with this name already exists in the project") from None
    _reschedule(job)
    _commit(s)
    return _out(s, job)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, s: Session = Depends(get_session), who: Principal = Depends(current)) -> JobOut:
    job = s.get(Job, job_id)
    if job is None or not who.sees(job.project_id):
        raise not_found("Job")
    return _out(s, job)


@router.patch("/jobs/{job_id}", response_model=JobOut)
def update_job(job_id: str, body: JobPatch, s: Session = Depends(get_session)) -> JobOut:
    job = s.get(Job, job_id)
    if job is None:
        raise not_found("Job")
    try:
        if body.name is not None:
            job.name = check_project_name(body.name)
        if body.environment_id is not None:
            env = s.get(Environment, body.environment_id)
            if env is None or env.project_id != job.project_id:
                raise ValueError("Environment not found in the job's project")
            job.environment_id = env.id
        if body.tasks is not None or body.steps is not None:
            job.tasks = _tasks(body.tasks, body.steps)
            job.steps = steps_of(job.tasks)
        if body.max_parallel is not None:
            job.max_parallel = _parallel(body.max_parallel)
        if body.run_after is not None:
            set_upstreams(s, job, body.run_after)
        if body.schedule_cron is not None:
            job.schedule_cron = check_cron(body.schedule_cron) if body.schedule_cron.strip() else None
        if body.schedule_timezone is not None:
            job.schedule_timezone = check_timezone(body.schedule_timezone)
        if body.schedule_enabled is not None:
            job.schedule_enabled = body.schedule_enabled
        if body.run_on_pull_request is not None:
            job.run_on_pull_request = body.run_on_pull_request
        if body.run_on_merge is not None:
            job.run_on_merge = body.run_on_merge
        if job.schedule_enabled and not job.schedule_cron:
            raise ValueError("Set a schedule before enabling it")
    except ValueError as exc:
        s.rollback()
        raise unprocessable(exc) from None
    _reschedule(job)
    job.updated_at = _now()
    _commit(s)
    return _out(s, job)


@router.delete("/jobs/{job_id}", status_code=204)
def delete_job(job_id: str, s: Session = Depends(get_session)) -> Response:
    job = s.get(Job, job_id)
    if job is None:
        raise not_found("Job")
    # Run history stays; it just no longer points at the job.
    s.execute(update(Run).where(Run.job_id == job_id).values(job_id=None))
    forget_job(s, job_id)
    s.delete(job)
    s.commit()
    return Response(status_code=204)
