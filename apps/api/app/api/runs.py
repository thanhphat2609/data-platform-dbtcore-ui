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

from ..db.models import Environment, Project, Run
from ..runner.base import RunStatus
from ..runs.manager import RunManager
from ..validation import check_dbt_command
from .deps import get_manager, get_session, new_id, not_found, unprocessable

router = APIRouter(prefix="/api/v1", tags=["runs"])


class RunIn(BaseModel):
    """Pick the environment by id, or by project and environment name (handy in CI)."""

    environment_id: str | None = None
    project: str | None = None
    environment: str | None = None
    command: list[str] = ["build"]
    trigger: Literal["api", "ui"] = "api"

    @model_validator(mode="after")
    def _one_target(self) -> "RunIn":
        if not self.environment_id and not (self.project and self.environment):
            raise ValueError("Give environment_id, or project and environment")
        return self


class RunOut(BaseModel):
    id: str
    status: RunStatus
    project_id: str
    project_name: str
    environment_id: str
    environment_name: str
    command: list[str]
    trigger: str
    git_branch: str
    git_sha: str | None
    exit_code: int | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


def _query():  # noqa: ANN202
    return (
        select(Run, Environment, Project)
        .join(Environment, Run.environment_id == Environment.id)
        .join(Project, Environment.project_id == Project.id)
    )


def _out(run: Run, env: Environment, project: Project) -> RunOut:
    return RunOut(
        id=run.id, status=RunStatus(run.status), project_id=project.id, project_name=project.name,
        environment_id=env.id, environment_name=env.name, command=run.command, trigger=run.trigger,
        git_branch=run.git_branch, git_sha=run.git_sha, exit_code=run.exit_code, error=run.error,
        created_at=run.created_at, started_at=run.started_at, finished_at=run.finished_at,
    )


def _load(s: Session, run_id: str) -> RunOut:
    row = s.execute(_query().where(Run.id == run_id)).first()
    if row is None:
        raise not_found("Run")
    return _out(*row)


@router.post("/runs", response_model=RunOut, status_code=202)
async def trigger_run(body: RunIn, request: Request, manager: RunManager = Depends(get_manager)) -> RunOut:
    # Async on purpose: the run task must be scheduled on the event loop, not a worker thread.
    try:
        command = check_dbt_command(body.command)
    except ValueError as exc:
        raise unprocessable(exc) from None
    sessions = request.app.state.sessions

    def create() -> RunOut:
        with sessions() as s:
            if body.environment_id:
                env = s.get(Environment, body.environment_id)
            else:
                env = s.scalar(
                    select(Environment).join(Project, Environment.project_id == Project.id)
                    .where(Project.name == body.project, Environment.name == body.environment)
                )
            if env is None:
                raise not_found("Environment")
            run = Run(id=new_id(), environment_id=env.id, command=command, status=RunStatus.QUEUED,
                      trigger=body.trigger, git_branch=env.git_branch)
            s.add(run)
            s.commit()
            return _load(s, run.id)

    run = await asyncio.to_thread(create)
    manager.submit(run.id)
    return run


@router.get("/runs", response_model=list[RunOut])
def list_runs(project_id: str | None = None, environment_id: str | None = None, status: RunStatus | None = None,
              limit: int = 50, s: Session = Depends(get_session)) -> list[RunOut]:
    q = _query().order_by(Run.created_at.desc()).limit(max(1, min(limit, 200)))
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
async def run_logs(run_id: str, request: Request, follow: bool = True, manager: RunManager = Depends(get_manager)):  # noqa: ANN201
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

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
