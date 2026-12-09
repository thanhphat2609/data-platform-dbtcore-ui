import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Environment, Job, Project, Run
from ..runner.base import RunStatus
from ..runs.create import check_steps, new_run
from ..runs.manager import RunManager
from .deps import get_manager, get_session, new_id, not_found, unprocessable

router = APIRouter(prefix="/api/v1", tags=["runs"])


class RunIn(BaseModel):
    """What to run, and where.

    - A saved job: `job_id`, or `project` + `job` (names, handy in CI). Its steps and environment are used.
    - Ad hoc: `environment_id`, or `project` + `environment`, with `steps` (or one `command`).
    """

    environment_id: str | None = None
    project: str | None = None
    environment: str | None = None
    job_id: str | None = None
    job: str | None = None
    command: list[str] | None = None
    steps: list[list[str]] | None = None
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
        if (self.job_id or self.job) and (self.command is not None or self.steps is not None):
            raise ValueError("A job runs its own steps: do not send command or steps with it")
        if self.command is not None and self.steps is not None:
            raise ValueError("Give command or steps, not both")
        return self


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
    trigger: str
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


def _query():  # noqa: ANN202
    return (
        select(Run, Environment, Project, Job.name)
        .join(Environment, Run.environment_id == Environment.id)
        .join(Project, Environment.project_id == Project.id)
        .outerjoin(Job, Run.job_id == Job.id)
    )


def _out(run: Run, env: Environment, project: Project, job_name: str | None) -> RunOut:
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
        trigger=run.trigger,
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


def _load(s: Session, run_id: str) -> RunOut:
    row = s.execute(_query().where(Run.id == run_id)).first()
    if row is None:
        raise not_found("Run")
    return _out(*row)


@router.post("/runs", response_model=RunOut, status_code=202)
async def trigger_run(body: RunIn, request: Request, manager: RunManager = Depends(get_manager)) -> RunOut:
    # Async on purpose: the run task must be scheduled on the event loop, not a worker thread.
    steps: list[list[str]] | None = None
    if not (body.job_id or body.job):
        try:
            if body.steps is not None:
                steps = check_steps(body.steps)
            else:  # one command; `build` when none is given
                steps = check_steps([body.command if body.command is not None else ["build"]])
        except ValueError as exc:
            raise unprocessable(exc) from None
    sessions = request.app.state.sessions

    def create() -> RunOut:
        with sessions() as s:
            job = None
            if body.job_id or body.job:
                job = (
                    s.get(Job, body.job_id)
                    if body.job_id
                    else s.scalar(
                        select(Job)
                        .join(Project, Job.project_id == Project.id)
                        .where(Project.name == body.project, Job.name == body.job)
                    )
                )
                if job is None:
                    raise not_found("Job")
                env = s.get(Environment, job.environment_id)
            elif body.environment_id:
                env = s.get(Environment, body.environment_id)
            else:
                env = s.scalar(
                    select(Environment)
                    .join(Project, Environment.project_id == Project.id)
                    .where(Project.name == body.project, Environment.name == body.environment)
                )
            if env is None:
                raise not_found("Environment")
            run = new_run(s, new_id(), env, steps or job.steps, body.trigger, job)
            s.commit()
            return _load(s, run.id)

    run = await asyncio.to_thread(create)
    manager.submit(run.id)
    return run


@router.get("/runs", response_model=list[RunOut])
def list_runs(
    project_id: str | None = None,
    environment_id: str | None = None,
    job_id: str | None = None,
    status: RunStatus | None = None,
    pull_request: int | None = None,
    limit: int = 50,
    s: Session = Depends(get_session),
) -> list[RunOut]:
    q = _query().order_by(Run.created_at.desc()).limit(max(1, min(limit, 200)))
    if pull_request is not None:
        q = q.where(Run.pull_request == pull_request)
    if job_id:
        q = q.where(Run.job_id == job_id)
    if project_id:
        q = q.where(Project.id == project_id)
    if environment_id:
        q = q.where(Environment.id == environment_id)
    if status:
        q = q.where(Run.status == status)
    return [_out(*row) for row in s.execute(q)]


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: str, s: Session = Depends(get_session)) -> RunOut:
    return _load(s, run_id)


@router.post("/runs/{run_id}/cancel", response_model=RunOut, status_code=202)
async def cancel_run(run_id: str, request: Request, manager: RunManager = Depends(get_manager)) -> RunOut:
    sessions = request.app.state.sessions

    def load() -> RunOut:
        with sessions() as s:
            return _load(s, run_id)

    run = await asyncio.to_thread(load)
    if run.status.finished:
        raise HTTPException(409, f"Run already {run.status}")
    if not await manager.cancel(run_id):
        raise HTTPException(409, "Run is not active in this API process")
    return await asyncio.to_thread(load)


@router.get("/runs/{run_id}/logs")
async def run_logs(  # noqa: ANN201
    run_id: str, request: Request, follow: bool = True, manager: RunManager = Depends(get_manager)
):
    """Server-Sent Events: one `data:` per log line (JSON string), then `event: end` with the status.
    With follow=false, the log so far as plain text."""
    sessions = request.app.state.sessions

    def load() -> RunOut:
        with sessions() as s:
            return _load(s, run_id)

    await asyncio.to_thread(load)  # 404 for unknown runs; the log path then uses a known id
    if not follow:
        path = manager.log_path(run_id)
        text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        return PlainTextResponse(text)

    async def events() -> AsyncIterator[str]:
        async for line in manager.follow_logs(run_id):
            if await request.is_disconnected():
                return
            yield f"data: {json.dumps(line)}\n\n"
        final = await asyncio.to_thread(load)
        yield f"event: end\ndata: {json.dumps({'status': final.status})}\n\n"

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
