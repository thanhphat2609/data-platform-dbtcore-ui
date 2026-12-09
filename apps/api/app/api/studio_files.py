"""/studio/{project_id}/files, /file, /move, /compile, /preview: editing and trying out a working copy."""

from __future__ import annotations

import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from ..auth import current
from ..studio import paths
from ..studio.dbt import Target, select_args
from ..users.principal import Principal
from .studio_support import Context, errors, load_context, load_target_rows, studio_of

router = APIRouter(prefix="/api/v1", tags=["studio"])
MAX_PREVIEW = 500


class FileOut(BaseModel):
    path: str
    content: str


class FileIn(BaseModel):
    content: str


class MoveIn(BaseModel):
    from_path: str
    to_path: str


class DbtIn(BaseModel):
    path: str | None = None  # a .sql file of the project
    sql: str | None = None  # or a query (Jinja allowed: ref, source, macros)
    limit: int = Field(default=100, ge=1, le=MAX_PREVIEW)


class DbtOut(BaseModel):
    ok: bool
    compiled: str | None
    columns: list[str] = []
    rows: list[list] = []
    errors: list[str] = []
    log: list[str] = []


async def _opened(request: Request, project_id: str, who: Principal) -> Context:
    ctx = await asyncio.to_thread(load_context, request.app.state.sessions, project_id, who)
    if ctx.workspace is None or not (studio_of(request).root(ctx.user.id, project_id) / ".git").is_dir():
        raise HTTPException(409, "Open a branch in the Studio first")
    return ctx


@router.get("/studio/{project_id}/files")
async def list_files(project_id: str, request: Request, who: Principal = Depends(current)) -> dict:
    ctx = await _opened(request, project_id, who)
    root = studio_of(request).root(ctx.user.id, project_id)
    files = await asyncio.to_thread(paths.list_files, root)
    return {"files": files, "subdir": ctx.project.subdir, "truncated": len(files) >= paths.MAX_FILES}


@router.get("/studio/{project_id}/file", response_model=FileOut)
async def read_file(
    project_id: str, request: Request, path: str = Query(...), who: Principal = Depends(current)
) -> FileOut:
    ctx = await _opened(request, project_id, who)
    with errors():
        content = await asyncio.to_thread(paths.read_text, studio_of(request).root(ctx.user.id, project_id), path)
    return FileOut(path=path, content=content)


@router.put("/studio/{project_id}/file", status_code=204)
async def write_file(
    project_id: str, body: FileIn, request: Request, path: str = Query(...), who: Principal = Depends(current)
) -> Response:
    ctx = await _opened(request, project_id, who)
    root = studio_of(request).root(ctx.user.id, project_id)
    with errors():
        await asyncio.to_thread(paths.write_text, root, path, body.content)
    return Response(status_code=204)


@router.delete("/studio/{project_id}/file", status_code=204)
async def delete_file(
    project_id: str, request: Request, path: str = Query(...), who: Principal = Depends(current)
) -> Response:
    ctx = await _opened(request, project_id, who)
    with errors():
        await asyncio.to_thread(paths.delete_file, studio_of(request).root(ctx.user.id, project_id), path)
    return Response(status_code=204)


@router.post("/studio/{project_id}/move", status_code=204)
async def move_file(project_id: str, body: MoveIn, request: Request, who: Principal = Depends(current)) -> Response:
    ctx = await _opened(request, project_id, who)
    root = studio_of(request).root(ctx.user.id, project_id)
    with errors():
        await asyncio.to_thread(paths.move_file, root, body.from_path, body.to_path)
    return Response(status_code=204)


async def _dbt(project_id: str, body: DbtIn, request: Request, who: Principal, preview: bool) -> DbtOut:
    ctx = await _opened(request, project_id, who)
    studio = studio_of(request)
    ws = ctx.workspace
    env, conn = await asyncio.to_thread(load_target_rows, request.app.state.sessions, ws.environment_id, project_id)
    project_dir = studio.project_dir(ctx.user.id, ctx.project)
    root = studio.root(ctx.user.id, project_id)
    with errors():
        if body.path:
            paths.safe_path(root, body.path)
        selection = select_args(project_dir, root, body.path, body.sql if not body.path else None)
        command = (
            ["show", *selection, "--limit", str(body.limit), "--output", "json"]
            if preview
            else [
                "compile",
                *selection,
            ]
        )
        target = Target(project_dir, studio.home(ctx.user.id, project_id) / "dbt", env, conn, ws.dev_schema)
        # One dbt command at a time per working copy: they share its target/ folder.
        async with studio.lock(ctx.user.id, project_id + ":dbt"):
            out = await studio.dbt.run(target, command, studio.settings.studio_timeout_seconds)
    return DbtOut(
        ok=out.ok and not out.errors,
        compiled=out.compiled,
        columns=out.columns,
        rows=out.rows,
        errors=out.errors,
        log=out.log[-60:],
    )


@router.post("/studio/{project_id}/compile", response_model=DbtOut)
async def compile_sql(project_id: str, body: DbtIn, request: Request, who: Principal = Depends(current)) -> DbtOut:
    return await _dbt(project_id, body, request, who, preview=False)


@router.post("/studio/{project_id}/preview", response_model=DbtOut)
async def preview(project_id: str, body: DbtIn, request: Request, who: Principal = Depends(current)) -> DbtOut:
    return await _dbt(project_id, body, request, who, preview=True)
