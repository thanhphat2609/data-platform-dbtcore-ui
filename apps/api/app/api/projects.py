import asyncio
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..connections.adapters import check_no_jinja
from ..connections.secrets import SecretBox, SecretsUnavailable
from ..db.models import Connection, Environment, Job, Project, Run
from ..git.access import AccessError, check_auth_for_url, generate_deploy_key, host_of, repo_path_of, resolve_access
from ..runs.checkout import CheckoutError, Git
from ..validation import check_git_branch, check_git_url, check_project_name, check_subdir
from .deps import get_session, get_settings, new_id, not_found, unprocessable

router = APIRouter(prefix="/api/v1", tags=["projects"])


class EnvironmentIn(BaseModel):
    name: str
    git_branch: str
    connection_id: str
    target_schema: str
    threads: int = Field(4, ge=1, le=64)


class EnvironmentPatch(BaseModel):
    git_branch: str | None = None
    connection_id: str | None = None
    target_schema: str | None = None
    threads: int | None = Field(None, ge=1, le=64)


class EnvironmentOut(BaseModel):
    id: str
    project_id: str
    name: str
    git_branch: str
    connection_id: str
    connection_name: str
    target_schema: str
    threads: int


GitAuth = Literal["none", "deploy_key", "token", "github_app"]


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


def _check_schema(value: str) -> str:
    value = value.strip()
    if not value or len(value) > 200:
        raise ValueError("Target schema is required")
    return check_no_jinja(value, "Target schema")


def _env_out(env: Environment, conn_name: str) -> EnvironmentOut:
    return EnvironmentOut(
        id=env.id, project_id=env.project_id, name=env.name, git_branch=env.git_branch,
        connection_id=env.connection_id, connection_name=conn_name,
        target_schema=env.target_schema, threads=env.threads,
    )


def _project_out(s: Session, p: Project) -> ProjectOut:
    rows = s.execute(
        select(Environment, Connection.name)
        .join(Connection, Environment.connection_id == Connection.id)
        .where(Environment.project_id == p.id)
        .order_by(Environment.name)
    ).all()
    return ProjectOut(
        id=p.id, name=p.name, git_url=p.git_url, subdir=p.subdir, git_auth=p.git_auth,
        git_public_key=p.git_public_key if p.git_auth == "deploy_key" else None,
        git_credentials_set=bool(p.git_secret_encrypted), github_repo=_github_repo(p.git_url),
        created_at=p.created_at, environments=[_env_out(e, cn) for e, cn in rows],
    )


def _github_repo(url: str) -> str | None:
    host = host_of(url)
    return repo_path_of(url) if host and (host == "github.com" or host.startswith("github.")) else None


def _set_access(p: Project, box: SecretBox, mode: str, token: str | None, username: str | None,
                new_key: bool) -> None:
    """Apply a repository-access change. Raises ValueError (422) or SecretsUnavailable."""
    check_auth_for_url(mode, p.git_url)
    if mode == "deploy_key":
        if new_key or p.git_auth != "deploy_key" or not p.git_secret_encrypted:
            private, public = generate_deploy_key(f"dbtui-{p.name}")
            p.git_secret_encrypted, p.git_public_key = box.encrypt({"private_key": private}), public
    elif mode == "token":
        if token is not None and not token.strip():
            raise ValueError("The token must not be empty")
        if token is None and (p.git_auth != "token" or not p.git_secret_encrypted):
            raise ValueError("Give the token the server should use to clone")
        current = box.decrypt(p.git_secret_encrypted) if p.git_auth == "token" else {}
        secret = {"token": token.strip() if token else current["token"],
                  "username": (username if username is not None else current.get("username", "")).strip()}
        p.git_secret_encrypted, p.git_public_key = box.encrypt(secret), ""
    else:  # none / github_app: nothing stored
        p.git_secret_encrypted, p.git_public_key = "", ""
    p.git_auth = mode


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(s: Session = Depends(get_session)) -> list[ProjectOut]:
    return [_project_out(s, p) for p in s.scalars(select(Project).order_by(Project.name))]


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, s: Session = Depends(get_session), st: Settings = Depends(get_settings)) -> ProjectOut:
    try:
        p = Project(id=new_id(), name=check_project_name(body.name), git_auth="none", git_secret_encrypted="",
                    git_public_key="", git_url=check_git_url(body.git_url, st.allow_local_repos),
                    subdir=check_subdir(body.subdir))
        _set_access(p, SecretBox(st.secret_key), body.git_auth, body.git_token, body.git_username, False)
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
def get_project(project_id: str, s: Session = Depends(get_session)) -> ProjectOut:
    p = s.get(Project, project_id)
    if p is None:
        raise not_found("Project")
    return _project_out(s, p)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(project_id: str, body: ProjectPatch, s: Session = Depends(get_session),
                   st: Settings = Depends(get_settings)) -> ProjectOut:
    p = s.get(Project, project_id)
    if p is None:
        raise not_found("Project")
    try:
        if body.git_url is not None:
            p.git_url = check_git_url(body.git_url, st.allow_local_repos)
        if body.subdir is not None:
            p.subdir = check_subdir(body.subdir)
        mode = body.git_auth or p.git_auth
        if (body.git_auth is not None or body.git_token is not None or body.git_username is not None
                or body.regenerate_deploy_key or body.git_url is not None):
            _set_access(p, SecretBox(st.secret_key), mode, body.git_token, body.git_username,
                        body.regenerate_deploy_key)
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
    return AccessCheck(ok=True, message=message, default_branch=default, branches=branches[:200],
                       missing_branches=missing)


def _short(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return " ".join(lines[-3:])[:500] or "Repository access failed"


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: str, s: Session = Depends(get_session)) -> Response:
    p = s.get(Project, project_id)
    if p is None:
        raise not_found("Project")
    if s.scalar(select(Environment.id).where(Environment.project_id == project_id).limit(1)):
        raise HTTPException(409, "Delete the project's environments first")
    s.delete(p)
    s.commit()
    return Response(status_code=204)


@router.post("/projects/{project_id}/environments", response_model=EnvironmentOut, status_code=201)
def create_environment(project_id: str, body: EnvironmentIn, s: Session = Depends(get_session)) -> EnvironmentOut:
    if s.get(Project, project_id) is None:
        raise not_found("Project")
    conn = s.get(Connection, body.connection_id)
    if conn is None:
        raise unprocessable(ValueError("Connection not found"))
    try:
        env = Environment(
            id=new_id(), project_id=project_id, name=check_project_name(body.name),
            git_branch=check_git_branch(body.git_branch), connection_id=conn.id,
            target_schema=_check_schema(body.target_schema), threads=body.threads,
        )
    except ValueError as exc:
        raise unprocessable(exc) from None
    s.add(env)
    try:
        s.commit()
    except IntegrityError:
        raise HTTPException(409, f"This project already has an environment named '{body.name}'") from None
    return _env_out(env, conn.name)


@router.patch("/environments/{env_id}", response_model=EnvironmentOut)
def update_environment(env_id: str, body: EnvironmentPatch, s: Session = Depends(get_session)) -> EnvironmentOut:
    env = s.get(Environment, env_id)
    if env is None:
        raise not_found("Environment")
    try:
        if body.git_branch is not None:
            env.git_branch = check_git_branch(body.git_branch)
        if body.target_schema is not None:
            env.target_schema = _check_schema(body.target_schema)
        if body.threads is not None:
            env.threads = body.threads
        if body.connection_id is not None:
            if s.get(Connection, body.connection_id) is None:
                raise ValueError("Connection not found")
            env.connection_id = body.connection_id
    except ValueError as exc:
        raise unprocessable(exc) from None
    s.commit()
    return _env_out(env, s.get(Connection, env.connection_id).name)


@router.delete("/environments/{env_id}", status_code=204)
def delete_environment(env_id: str, s: Session = Depends(get_session)) -> Response:
    env = s.get(Environment, env_id)
    if env is None:
        raise not_found("Environment")
    if s.scalar(select(Job.id).where(Job.environment_id == env_id).limit(1)):
        raise HTTPException(409, "Environment is used by jobs: move or delete them first")
    if s.scalar(select(Run.id).where(Run.environment_id == env_id).limit(1)):
        raise HTTPException(409, "Environment has run history and cannot be deleted")
    s.delete(env)
    s.commit()
    return Response(status_code=204)
