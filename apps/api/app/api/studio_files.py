"""/studio/{project_id}/files, /file, /move, /compile, /preview: editing and trying out a working copy."""

from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from ..auth import current
from ..studio import paths
from ..studio.dbt import preview_limit_args, select_args
from ..users.principal import Principal
from .studio_support import dbt_target, errors, opened_context, studio_of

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


@router.get("/studio/{project_id}/files")
async def list_files(project_id: str, request: Request, who: Principal = Depends(current)) -> dict:
    ctx = await opened_context(request, project_id, who)
    root = studio_of(request).root(ctx.user.id, project_id)
    files = await asyncio.to_thread(paths.list_files, root)
    return {"files": files, "subdir": ctx.project.subdir, "truncated": len(files) >= paths.MAX_FILES}


@router.get("/studio/{project_id}/file", response_model=FileOut)
async def read_file(
    project_id: str, request: Request, path: str = Query(...), who: Principal = Depends(current)
) -> FileOut:
    ctx = await opened_context(request, project_id, who)
    with errors():
        content = await asyncio.to_thread(paths.read_text, studio_of(request).root(ctx.user.id, project_id), path)
    return FileOut(path=path, content=content)


@router.put("/studio/{project_id}/file", status_code=204)
async def write_file(
    project_id: str, body: FileIn, request: Request, path: str = Query(...), who: Principal = Depends(current)
) -> Response:
    ctx = await opened_context(request, project_id, who)
    root = studio_of(request).root(ctx.user.id, project_id)
    with errors():
        await asyncio.to_thread(paths.write_text, root, path, body.content)
    return Response(status_code=204)


@router.delete("/studio/{project_id}/file", status_code=204)
async def delete_file(
    project_id: str, request: Request, path: str = Query(...), who: Principal = Depends(current)
) -> Response:
    ctx = await opened_context(request, project_id, who)
    with errors():
        await asyncio.to_thread(paths.delete_file, studio_of(request).root(ctx.user.id, project_id), path)
    return Response(status_code=204)


@router.post("/studio/{project_id}/move", status_code=204)
async def move_file(project_id: str, body: MoveIn, request: Request, who: Principal = Depends(current)) -> Response:
    ctx = await opened_context(request, project_id, who)
    root = studio_of(request).root(ctx.user.id, project_id)
    with errors():
        await asyncio.to_thread(paths.move_file, root, body.from_path, body.to_path)
    return Response(status_code=204)


def _source(root: Path, body: DbtIn) -> str:
    """The SQL text a preview runs: the query, or the model file (empty when it cannot be read)."""
    if not body.path:
        return body.sql or ""
    try:
        return (root / body.path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


async def _dbt(project_id: str, body: DbtIn, request: Request, who: Principal, preview: bool) -> DbtOut:
    ctx = await opened_context(request, project_id, who)
    studio = studio_of(request)
    target = await dbt_target(request, ctx)
    root = studio.root(ctx.user.id, project_id)
    if studio.busy(ctx.user.id, project_id):
        raise HTTPException(409, "Wait for the dbt command in the terminal to finish")
    with errors():
        if body.path:
            paths.safe_path(root, body.path)
        selection = select_args(target.project_dir, root, body.path, body.sql if not body.path else None)
        limit = preview_limit_args(_source(root, body), body.limit)
        command = ["show", *selection, *limit] if preview else ["compile", *selection]
        async with studio.dbt_lock(ctx.user.id, project_id):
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
