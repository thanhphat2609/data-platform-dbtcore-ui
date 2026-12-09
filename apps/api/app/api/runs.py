import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import PlainTextResponse, StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current
from ..db.models import Environment, Job, Project, Run
from ..jobs.dag import MAX_PARALLEL, check_tasks
from ..runner.base import RunStatus
from ..runs.create import adhoc_tasks, new_job_run, new_run
from ..runs.manager import RunManager
from ..runs.tasks_store import load_tasks, tasks_of_runs
from ..users.principal import Principal
from .deps import get_manager, get_session, new_id, not_found, unprocessable
from .run_schemas import RunIn, RunOut, run_out, run_query

router = APIRouter(prefix="/api/v1", tags=["runs"])


def _load(s: Session, run_id: str, who: Principal) -> RunOut:
    row = s.execute(run_query().where(Run.id == run_id)).first()
    if row is None or not who.sees(row[2].id):
        raise not_found("Run")
    return run_out(*row, load_tasks(s, run_id))


@router.post("/runs", response_model=RunOut, status_code=202)
async def trigger_run(body: RunIn, request: Request, manager: RunManager = Depends(get_manager)) -> RunOut:
    # Async on purpose: the run task must be scheduled on the event loop, not a worker thread.
    tasks: list[dict] | None = None
    if not (body.job_id or body.job):
        try:
            if not 1 <= body.max_parallel <= MAX_PARALLEL:
                raise ValueError(f"Parallel tasks must be 1 to {MAX_PARALLEL}")
            if body.tasks is not None:
                tasks = check_tasks([t.model_dump() for t in body.tasks])
            elif body.steps is not None:
                tasks = adhoc_tasks(body.steps)
            else:  # one command; `build` when none is given
                tasks = adhoc_tasks([body.command if body.command is not None else ["build"]])
        except ValueError as exc:
            raise unprocessable(exc) from None
    sessions = request.app.state.sessions
    who = current(request)

    def create() -> RunOut:
        with sessions() as s:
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
                if job is None or not who.sees(job.project_id):
                    raise not_found("Job")
                run = new_job_run(s, new_id(), job, body.trigger, created_by=who.name)
                s.commit()
                return _load(s, run.id, who)
            if body.environment_id:
                env = s.get(Environment, body.environment_id)
            else:
                env = s.scalar(
                    select(Environment)
                    .join(Project, Environment.project_id == Project.id)
                    .where(Project.name == body.project, Environment.name == body.environment)
                )
            if env is None or not who.sees(env.project_id):
                raise not_found("Environment")
            run = new_run(s, new_id(), env, tasks, body.trigger, max_parallel=body.max_parallel, created_by=who.name)
            s.commit()
            return _load(s, run.id, who)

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
    who: Principal = Depends(current),
) -> list[RunOut]:
    q = run_query().order_by(Run.created_at.desc()).limit(max(1, min(limit, 200)))
    if who.project_id:
        q = q.where(Project.id == who.project_id)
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
    rows = s.execute(q).all()
    tasks = tasks_of_runs(s, [row[0].id for row in rows])
    return [run_out(*row, tasks[row[0].id]) for row in rows]


@router.get("/runs/{run_id}", response_model=RunOut)
def get_run(run_id: str, s: Session = Depends(get_session), who: Principal = Depends(current)) -> RunOut:
    return _load(s, run_id, who)


@router.post("/runs/{run_id}/cancel", response_model=RunOut, status_code=202)
async def cancel_run(run_id: str, request: Request, manager: RunManager = Depends(get_manager)) -> RunOut:
    sessions = request.app.state.sessions
    who = current(request)

    def load() -> RunOut:
        with sessions() as s:
            return _load(s, run_id, who)

    run = await asyncio.to_thread(load)
    if run.status.finished:
        raise HTTPException(409, f"Run already {run.status}")
    if not await manager.cancel(run_id):
        raise HTTPException(409, "Run is not active in this API process")
    return await asyncio.to_thread(load)


@router.get("/runs/{run_id}/logs")
async def run_logs(  # noqa: ANN201
    run_id: str,
    request: Request,
    follow: bool = True,
    task: str | None = None,
    manager: RunManager = Depends(get_manager),
):
    """Server-Sent Events: one `data:` per log line (JSON string), then `event: end` with the status.
    With follow=false, the log so far as plain text. With `task`, only that task's lines (in runs
    of several tasks, each line of a task starts with `[<task>] `)."""
    prefix = f"[{task}] " if task else ""
    sessions = request.app.state.sessions
    who = current(request)

    def load() -> RunOut:
        with sessions() as s:
            return _load(s, run_id, who)

    await asyncio.to_thread(load)  # 404 for unknown runs; the log path then uses a known id
    if not follow:
        path = manager.log_path(run_id)
        text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
        if prefix:
            text = "".join(line for line in text.splitlines(keepends=True) if line.startswith(prefix))
        return PlainTextResponse(text)

    async def events() -> AsyncIterator[str]:
        async for line in manager.follow_logs(run_id):
            if await request.is_disconnected():
                return
            if not line.startswith(prefix):
                continue
            yield f"data: {json.dumps(line)}\n\n"
        final = await asyncio.to_thread(load)
        yield f"event: end\ndata: {json.dumps({'status': final.status})}\n\n"

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )
