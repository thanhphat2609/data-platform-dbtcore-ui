"""/studio/{project_id}/commands: the Studio terminal (dbt commands on a person's own working copy)."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select

from ..auth import current
from ..db.models import StudioCommand
from ..studio.commands import parse_command
from ..studio.terminal import Terminal
from ..users.audit import record
from ..users.principal import Principal
from .deps import new_id
from .studio_support import Context, dbt_target, load_context, opened_context, studio_of

router = APIRouter(prefix="/api/v1", tags=["studio"])
HISTORY = 20


class CommandIn(BaseModel):
    command: str  # as typed: "dbt build -s my_model+" or "build -s my_model+"


class CommandOut(BaseModel):
    id: str
    command: list[str]
    branch: str
    dev_schema: str
    status: str
    exit_code: int | None
    error: str | None
    started_at: datetime
    finished_at: datetime | None


def _terminal(request: Request) -> Terminal:
    return request.app.state.terminal


def _out(row: StudioCommand) -> CommandOut:
    return CommandOut(
        id=row.id,
        command=row.command,
        branch=row.branch,
        dev_schema=row.dev_schema,
        status=row.status,
        exit_code=row.exit_code,
        error=row.error,
        started_at=row.started_at,
        finished_at=row.finished_at,
    )


def _insert(request: Request, who: Principal, ctx: Context, cid: str, args: list[str]) -> CommandOut:
    ws = ctx.workspace
    with request.app.state.sessions() as s:
        row = StudioCommand(
            id=cid, user_id=ctx.user.id, project_id=ctx.project.id, command=args, branch=ws.branch,
            dev_schema=ws.dev_schema,
        )  # fmt: skip
        s.add(row)
        record(s, who, "studio.command", ctx.project.id, f"{ws.branch}: dbt {' '.join(args)}"[:500])
        s.commit()
        s.refresh(row)
        return _out(row)


def _load(request: Request, ctx: Context, cid: str) -> CommandOut:
    """Only the person who ran a command sees it: its output can show their development data."""
    with request.app.state.sessions() as s:
        row = s.get(StudioCommand, cid)
        if row is None or row.user_id != ctx.user.id or row.project_id != ctx.project.id:
            raise HTTPException(404, "Command not found")
        return _out(row)


@router.post("/studio/{project_id}/commands", response_model=CommandOut, status_code=202)
async def run_command(project_id: str, body: CommandIn, request: Request, who: Principal = Depends(current)):
    try:
        args = parse_command(body.command)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    ctx = await opened_context(request, project_id, who)
    target = await dbt_target(request, ctx)
    lock = studio_of(request).dbt_lock(ctx.user.id, project_id)
    if lock.locked():
        raise HTTPException(409, "A dbt command is already running on your working copy")
    await lock.acquire()  # does not wait: nothing awaited since the check
    try:
        out = await asyncio.to_thread(_insert, request, who, ctx, new_id(), args)
    except BaseException:
        lock.release()
        raise
    _terminal(request).start(out.id, target, args, lock)
    return out


@router.get("/studio/{project_id}/commands", response_model=list[CommandOut])
async def list_commands(project_id: str, request: Request, who: Principal = Depends(current)):
    ctx = await asyncio.to_thread(load_context, request.app.state.sessions, project_id, who)

    def load() -> list[CommandOut]:
        with request.app.state.sessions() as s:
            rows = s.scalars(
                select(StudioCommand)
                .where(StudioCommand.user_id == ctx.user.id, StudioCommand.project_id == project_id)
                .order_by(StudioCommand.started_at.desc())
                .limit(HISTORY)
            )
            return [_out(r) for r in rows]

    return await asyncio.to_thread(load)


@router.get("/studio/{project_id}/commands/{command_id}", response_model=CommandOut)
async def get_command(project_id: str, command_id: str, request: Request, who: Principal = Depends(current)):
    ctx = await asyncio.to_thread(load_context, request.app.state.sessions, project_id, who)
    return await asyncio.to_thread(_load, request, ctx, command_id)


@router.get("/studio/{project_id}/commands/{command_id}/logs")
async def command_logs(project_id: str, command_id: str, request: Request, who: Principal = Depends(current)):
    """Server-Sent Events like a run's logs: one `data:` per line (JSON string), then `event: end`."""
    ctx = await asyncio.to_thread(load_context, request.app.state.sessions, project_id, who)
    await asyncio.to_thread(_load, request, ctx, command_id)
    terminal = _terminal(request)

    async def events() -> AsyncIterator[str]:
        async for line in terminal.follow(command_id):
            if await request.is_disconnected():
                return
            yield f"data: {json.dumps(line)}\n\n"
        final = await asyncio.to_thread(_load, request, ctx, command_id)
        yield f"event: end\ndata: {json.dumps({'status': final.status})}\n\n"

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
    )


@router.post("/studio/{project_id}/commands/{command_id}/cancel", response_model=CommandOut)
async def cancel_command(project_id: str, command_id: str, request: Request, who: Principal = Depends(current)):
    ctx = await asyncio.to_thread(load_context, request.app.state.sessions, project_id, who)
    out = await asyncio.to_thread(_load, request, ctx, command_id)
    if not _terminal(request).cancel(command_id):
        raise HTTPException(409, f"The command is not running ({out.status})")
    return out
