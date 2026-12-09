from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..connections.adapters import check_no_jinja
from ..db.models import Connection, Environment, Job, Project, Run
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


class ProjectIn(BaseModel):
    name: str
    git_url: str
    subdir: str = ""


class ProjectOut(BaseModel):
    id: str
    name: str
    git_url: str
    subdir: str
    created_at: datetime
    environments: list[EnvironmentOut]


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
    return ProjectOut(id=p.id, name=p.name, git_url=p.git_url, subdir=p.subdir, created_at=p.created_at,
                      environments=[_env_out(e, cn) for e, cn in rows])


@router.get("/projects", response_model=list[ProjectOut])
def list_projects(s: Session = Depends(get_session)) -> list[ProjectOut]:
    return [_project_out(s, p) for p in s.scalars(select(Project).order_by(Project.name))]


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(body: ProjectIn, s: Session = Depends(get_session), st: Settings = Depends(get_settings)) -> ProjectOut:
    try:
        p = Project(id=new_id(), name=check_project_name(body.name),
                    git_url=check_git_url(body.git_url, st.allow_local_repos), subdir=check_subdir(body.subdir))
    except ValueError as exc:
        raise unprocessable(exc) from None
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
