"""Projects and their repository access. Environments are in environments.py."""

import asyncio
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..auth import current
from ..config import Settings
from ..connections.secrets import SecretBox, SecretsUnavailable
from ..db.models import Connection, Environment, Project
from ..git.access import AccessError, resolve_access
from ..git.project_access import github_repo, set_access
from ..runs.checkout import CheckoutError, Git
from ..users.principal import Principal
from ..validation import check_git_url, check_project_name, check_subdir
from .deps import get_session, get_settings, new_id, not_found, unprocessable
from .environments import EnvironmentOut, env_out

GitAuth = Literal["none", "deploy_key", "token", "github_app"]

router = APIRouter(prefix="/api/v1", tags=["projects"])


class ProjectIn(BaseModel):
    name: str
    git_url: str
    subdir: str = ""
    # Repository access. "deploy_key" generates a key pair: add the public key to the repository.
    git_auth: GitAuth = "none"
    git_token: str | None = None  # for "token"; write-only
    git_username: str | None = None  # for "token"; default x-access-token (GitHub)


class ProjectPatch(BaseModel):
    git_url: str | None = None
    subdir: str | None = None
    git_auth: GitAuth | None = None
    git_token: str | None = None  # replaces the stored token
    git_username: str | None = None
    regenerate_deploy_key: bool = False


class ProjectOut(BaseModel):
    id: str
    name: str
    git_url: str
    subdir: str
    git_auth: GitAuth
    git_public_key: str | None  # deploy key to add to the repository (read-only access is enough)
    git_credentials_set: bool
    github_repo: str | None  # owner/name when the repository is on GitHub
    created_at: datetime
    environments: list[EnvironmentOut]


class AccessCheck(BaseModel):
    ok: bool
    message: str
    default_branch: str | None = None
    branches: list[str] = []
    missing_branches: list[str] = []  # environment branches the repository does not have


def _project_out(s: Session, p: Project) -> ProjectOut:
    rows = s.execute(
        select(Environment, Connection.name)
        .join(Connection, Environment.connection_id == Connection.id)
        .where(Environment.project_id == p.id)
        .order_by(Environment.name)
    ).all()
    return ProjectOut(
        id=p.id,
        name=p.name,
        git_url=p.git_url,
        subdir=p.subdir,
        git_auth=p.git_auth,
        git_public_key=p.git_public_key if p.git_auth == "deploy_key" else None,
        git_credentials_set=bool(p.git_secret_encrypted),
        github_repo=github_repo(p.git_url),
        created_at=p.created_at,
        environments=[env_out(e, cn) for e, cn in rows],
    )


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(s: Session = Depends(get_session), who: Principal = Depends(current)) -> list[ProjectOut]:
    q = select(Project).order_by(Project.name)
    if who.project_id:
        q = q.where(Project.id == who.project_id)
    return [_project_out(s, p) for p in s.scalars(q)]


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(
    body: ProjectIn, s: Session = Depends(get_session), st: Settings = Depends(get_settings)
) -> ProjectOut:
    try:
        p = Project(
            id=new_id(),
            name=check_project_name(body.name),
            git_auth="none",
            git_secret_encrypted="",
            git_public_key="",
            git_url=check_git_url(body.git_url, st.allow_local_repos),
            subdir=check_subdir(body.subdir),
        )
        set_access(p, SecretBox(st.secret_key), body.git_auth, body.git_token, body.git_username, False)
    except ValueError as exc:
        raise unprocessable(exc) from None
    except SecretsUnavailable as exc:
        raise HTTPException(503, str(exc)) from None
    s.add(p)
    try:
        s.commit()
    except IntegrityError:
        raise HTTPException(409, f"A project named '{body.name}' already exists") from None
    return _project_out(s, p)


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: str, s: Session = Depends(get_session), who: Principal = Depends(current)) -> ProjectOut:
    p = s.get(Project, project_id)
    if p is None or not who.sees(p.id):
        raise not_found("Project")
    return _project_out(s, p)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: str, body: ProjectPatch, s: Session = Depends(get_session), st: Settings = Depends(get_settings)
) -> ProjectOut:
    p = s.get(Project, project_id)
    if p is None:
        raise not_found("Project")
    try:
        if body.git_url is not None:
            p.git_url = check_git_url(body.git_url, st.allow_local_repos)
        if body.subdir is not None:
            p.subdir = check_subdir(body.subdir)
        mode = body.git_auth or p.git_auth
        if (
            body.git_auth is not None
            or body.git_token is not None
            or body.git_username is not None
            or body.regenerate_deploy_key
            or body.git_url is not None
        ):
            set_access(p, SecretBox(st.secret_key), mode, body.git_token, body.git_username, body.regenerate_deploy_key)
    except ValueError as exc:
        s.rollback()
        raise unprocessable(exc) from None
    except SecretsUnavailable as exc:
        s.rollback()
        raise HTTPException(503, str(exc)) from None
    s.commit()
    return _project_out(s, p)


@router.post("/projects/{project_id}/check-access", response_model=AccessCheck)
async def check_access(project_id: str, request: Request) -> AccessCheck:
    """Try to list the repository's branches with the project's credentials."""
    sessions, st = request.app.state.sessions, request.app.state.settings

    def load() -> tuple[Project, list[str]]:
        with sessions() as s:
            p = s.get(Project, project_id)
            if p is None:
                raise not_found("Project")
            branches = list(s.scalars(select(Environment.git_branch).where(Environment.project_id == project_id)))
            s.expunge(p)
            return p, branches

    p, env_branches = await asyncio.to_thread(load)
    try:
        access = await resolve_access(p, SecretBox(st.secret_key), request.app.state.github)
        with tempfile.TemporaryDirectory(prefix="dbtui-access-") as scratch:
            async with Git(p.git_url, access, Path(scratch), st.known_hosts_path) as git:
                default, branches = await asyncio.wait_for(git.branches(), timeout=60)
    except (AccessError, CheckoutError) as exc:
        return AccessCheck(ok=False, message=_short(str(exc)))
    except TimeoutError:
        return AccessCheck(ok=False, message="The repository did not answer within 60 seconds")
    missing = sorted({b for b in env_branches if b not in branches})
    message = f"Connected: {len(branches)} branch(es)"
    if missing:
        message += f"; missing: {', '.join(missing)}"
    return AccessCheck(
        ok=True, message=message, default_branch=default, branches=branches[:200], missing_branches=missing
    )


def _short(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return " ".join(lines[-3:])[:500] or "Repository access failed"


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: str, request: Request, s: Session = Depends(get_session)) -> Response:
    p = s.get(Project, project_id)
    if p is None:
        raise not_found("Project")
    if s.scalar(select(Environment.id).where(Environment.project_id == project_id).limit(1)):
        raise HTTPException(409, "Delete the project's environments first")
    s.delete(p)
    s.commit()
    request.app.state.studio.forget_project(project_id)  # everyone's Studio working copies of it
    return Response(status_code=204)
