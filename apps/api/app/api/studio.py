"""/studio/{project_id}: a person's working copy of a project: branch, changes, commit and push, pull requests.

Files, compile and preview are in studio_files.py. Everything here needs the developer role (policy.py).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from ..auth import current
from ..db.models import Environment, StudioWorkspace
from ..git.access import host_of, repo_path_of
from ..studio.repo import Status
from ..studio.service import check_schema, default_dev_schema
from ..users.audit import record
from ..users.principal import Principal
from ..validation import check_git_branch
from .deps import new_id
from .studio_support import Context, check_idle, errors, load_context, studio_of

router = APIRouter(prefix="/api/v1", tags=["studio"])


class StatusOut(BaseModel):
    head: str | None
    ahead: int
    behind: int
    remote_exists: bool
    changes: list[dict]


class WorkspaceOut(BaseModel):
    open: bool
    branch: str | None = None
    base_branch: str | None = None
    environment_id: str | None = None
    dev_schema: str
    protected: bool = False  # an environment deploys from this branch: commits are refused
    status: StatusOut | None = None


class OpenIn(BaseModel):
    branch: str
    create_from: str | None = None  # a new branch from this one; None = an existing branch
    environment_id: str | None = None
    dev_schema: str | None = None


class CommitIn(BaseModel):
    message: str = Field(min_length=1, max_length=5000)


class DiscardIn(BaseModel):
    paths: list[str] | None = None  # None = everything


class PullRequestIn(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    body: str = Field(default="", max_length=20000)


def _status_out(st: Status) -> StatusOut:
    return StatusOut(head=st.head, ahead=st.ahead, behind=st.behind, remote_exists=st.remote_exists, changes=st.changes)


async def _context(request: Request, project_id: str, who: Principal) -> Context:
    return await asyncio.to_thread(load_context, request.app.state.sessions, project_id, who)


def _opened(ctx: Context, request: Request) -> StudioWorkspace:
    if ctx.workspace is None or not (studio_of(request).root(ctx.user.id, ctx.project.id) / ".git").is_dir():
        raise HTTPException(409, "Open a branch in the Studio first")
    return ctx.workspace


@router.get("/studio/{project_id}", response_model=WorkspaceOut)
async def get_workspace(project_id: str, request: Request, who: Principal = Depends(current)) -> WorkspaceOut:
    ctx = await _context(request, project_id, who)
    studio, ws = studio_of(request), ctx.workspace
    if ws is None or not (studio.root(ctx.user.id, project_id) / ".git").is_dir():
        schema = ws.dev_schema if ws else default_dev_schema(ctx.user.email)
        return WorkspaceOut(open=False, dev_schema=schema, environment_id=ws.environment_id if ws else None)
    with errors():
        async with studio.lock(ctx.user.id, project_id), studio.copy(ctx.project, ctx.user) as wc:
            st = await wc.status()
    return WorkspaceOut(
        open=True,
        branch=st.branch,
        base_branch=ws.base_branch,
        environment_id=ws.environment_id,
        dev_schema=ws.dev_schema,
        protected=st.branch in ctx.protected,
        status=_status_out(st),
    )


@router.get("/studio/{project_id}/branches")
async def list_branches(project_id: str, request: Request, who: Principal = Depends(current)) -> dict:
    ctx = await _context(request, project_id, who)
    with errors():
        async with studio_of(request).copy(ctx.project, ctx.user) as wc:
            wc.root.parent.mkdir(parents=True, exist_ok=True)
            default, names = await wc.remote_branches()
    return {"default": default, "branches": names, "protected": sorted(ctx.protected)}


@router.put("/studio/{project_id}", response_model=WorkspaceOut)
async def open_workspace(
    project_id: str, body: OpenIn, request: Request, who: Principal = Depends(current)
) -> WorkspaceOut:
    ctx = await _context(request, project_id, who)
    studio = studio_of(request)
    try:
        branch = check_git_branch(body.branch.strip())
        base = check_git_branch(body.create_from.strip()) if body.create_from else None
        schema = check_schema(body.dev_schema) if body.dev_schema else None
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    if body.environment_id:
        await asyncio.to_thread(_check_environment, request, body.environment_id, project_id)
    check_idle(request, ctx)
    with errors():
        async with studio.lock(ctx.user.id, project_id), studio.copy(ctx.project, ctx.user) as wc:
            wc.root.parent.mkdir(parents=True, exist_ok=True)
            default, names = await wc.remote_branches()
            current_branch = (await wc.status()).branch if wc.exists else None
            if base is not None and (branch in names or branch == current_branch):
                raise HTTPException(409, f"Branch '{branch}' already exists: open it instead")
            if base is None and branch not in names and branch != current_branch:
                raise HTTPException(422, f"Branch '{branch}' does not exist: create it from another branch")
            if base is not None and base not in names:
                raise HTTPException(422, f"Branch '{base}' does not exist")
            if not wc.exists:
                await wc.clone(base or branch)
                current_branch = base or branch
            if base is not None or current_branch != branch:
                await wc.switch(branch, base)
    previous = ctx.workspace
    values = {
        "branch": branch,
        "base_branch": base or (previous.base_branch if previous and previous.branch == branch else default or branch),
        "environment_id": body.environment_id or (previous.environment_id if previous else None),
        "dev_schema": schema or (previous.dev_schema if previous else default_dev_schema(ctx.user.email)),
    }
    await asyncio.to_thread(_save, request, ctx, values)
    return await get_workspace(project_id, request, who)


def _check_environment(request: Request, environment_id: str, project_id: str) -> None:
    with request.app.state.sessions() as s:
        env = s.get(Environment, environment_id)
        if env is None or env.project_id != project_id:
            raise HTTPException(422, "Choose an environment of this project")


def _save(request: Request, ctx: Context, values: dict) -> None:
    with request.app.state.sessions.begin() as s:
        ws = s.get(StudioWorkspace, ctx.workspace.id) if ctx.workspace else None
        if ws is None:
            ws = StudioWorkspace(id=new_id(), user_id=ctx.user.id, project_id=ctx.project.id, **values)
            s.add(ws)
        else:
            for key, value in values.items():
                setattr(ws, key, value)
        ws.updated_at = datetime.now(UTC)


@router.get("/studio/{project_id}/diff")
async def get_diff(project_id: str, request: Request, who: Principal = Depends(current)) -> dict:
    ctx = await _context(request, project_id, who)
    _opened(ctx, request)
    studio = studio_of(request)
    with errors():
        async with studio.lock(ctx.user.id, project_id), studio.copy(ctx.project, ctx.user) as wc:
            return {"diff": await wc.diff()}


@router.post("/studio/{project_id}/discard", response_model=WorkspaceOut)
async def discard(
    project_id: str, body: DiscardIn, request: Request, who: Principal = Depends(current)
) -> WorkspaceOut:
    ctx = await _context(request, project_id, who)
    _opened(ctx, request)
    check_idle(request, ctx)
    studio = studio_of(request)
    with errors():
        async with studio.lock(ctx.user.id, project_id), studio.copy(ctx.project, ctx.user) as wc:
            known = {c["path"] for c in (await wc.status()).changes}
            if body.paths is not None and not set(body.paths) <= known:
                raise HTTPException(422, "Only changed files can be discarded")
            await wc.discard(body.paths)
    return await get_workspace(project_id, request, who)


@router.post("/studio/{project_id}/commit", response_model=WorkspaceOut)
async def commit(project_id: str, body: CommitIn, request: Request, who: Principal = Depends(current)) -> WorkspaceOut:
    ctx = await _context(request, project_id, who)
    _opened(ctx, request)
    studio = studio_of(request)
    with errors():
        async with studio.lock(ctx.user.id, project_id), studio.copy(ctx.project, ctx.user) as wc:
            branch = (await wc.status()).branch
            if branch in ctx.protected:
                raise HTTPException(409, f"An environment deploys from '{branch}': commit on your own branch")
            sha = await wc.commit(body.message)
            await wc.push(branch)
    await asyncio.to_thread(_audit, request, who, "studio.commit", project_id, f"{branch} {sha[:12]}")
    return await get_workspace(project_id, request, who)


@router.post("/studio/{project_id}/pull", response_model=WorkspaceOut)
async def pull(project_id: str, request: Request, who: Principal = Depends(current)) -> WorkspaceOut:
    ctx = await _context(request, project_id, who)
    _opened(ctx, request)
    check_idle(request, ctx)
    studio = studio_of(request)
    with errors():
        async with studio.lock(ctx.user.id, project_id), studio.copy(ctx.project, ctx.user) as wc:
            st = await wc.status()
            if st.changes:
                raise HTTPException(409, "Commit or discard your changes before pulling")
            if st.remote_exists:
                await wc.pull(st.branch)
    return await get_workspace(project_id, request, who)


@router.post("/studio/{project_id}/pull-request")
async def pull_request(
    project_id: str, body: PullRequestIn, request: Request, who: Principal = Depends(current)
) -> dict:
    ctx = await _context(request, project_id, who)
    ws = _opened(ctx, request)
    studio = studio_of(request)
    with errors():
        async with studio.lock(ctx.user.id, project_id), studio.copy(ctx.project, ctx.user) as wc:
            st = await wc.status()
    if not st.remote_exists or st.ahead:
        raise HTTPException(409, "Commit and push your changes first")
    if st.branch == ws.base_branch:
        raise HTTPException(409, "A pull request needs a branch other than the one it merges into")
    repo, github = repo_path_of(ctx.project.git_url), studio.github
    uses_app = ctx.project.git_auth == "github_app" and github is not None and github.configured
    if uses_app and repo:
        from ..github.client import GitHubError

        try:
            url = await github.find_pull_request(repo, st.branch)
            kind = "existing" if url else "created"
            if url is None:
                url = await github.create_pull_request(repo, st.branch, ws.base_branch, body.title, body.body)
        except GitHubError as exc:
            raise HTTPException(502, str(exc)) from None
        if kind == "created":
            await asyncio.to_thread(_audit, request, who, "studio.pull_request", project_id, url)
        return {"url": url, "kind": kind}
    if repo and host_of(ctx.project.git_url) == "github.com":
        url = f"https://github.com/{repo}/compare/{ws.base_branch}...{st.branch}?expand=1"
        return {"url": url, "kind": "compare"}  # GitHub opens a pull request form
    raise HTTPException(409, "Open the pull request on your git host: this repository is not on GitHub")


def _audit(request: Request, who: Principal, action: str, target: str, detail: str) -> None:
    with request.app.state.sessions() as s:
        record(s, who, action, target, detail)
        s.commit()
