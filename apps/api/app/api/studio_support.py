"""What every Studio route needs: the project, the person, their workspace row, and error mapping."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from fastapi import HTTPException, Request
from sqlalchemy import select

from ..db.models import Connection, Environment, Project, StudioWorkspace, User
from ..git.access import AccessError
from ..studio.dbt import DbtError, Target
from ..studio.paths import PathError
from ..studio.repo import Conflict, RepoError
from ..studio.service import Studio
from ..users.principal import Principal


@dataclass
class Context:
    project: Project
    user: User
    workspace: StudioWorkspace | None
    protected: set[str]  # branches environments deploy from: no commits from the Studio


def studio_of(request: Request) -> Studio:
    return request.app.state.studio


def load_context(sessions, project_id: str, who: Principal) -> Context:  # noqa: ANN001
    if who.user_id is None:
        raise HTTPException(403, "The Studio is for people: sign in, or use an API token you created")
    who.check_project(project_id, "Project")
    with sessions() as s:
        project = s.get(Project, project_id)
        user = s.get(User, who.user_id)
        if project is None:
            raise HTTPException(404, "Project not found")
        if user is None:
            raise HTTPException(403, "Unknown user")
        workspace = s.scalar(
            select(StudioWorkspace).where(StudioWorkspace.user_id == user.id, StudioWorkspace.project_id == project_id)
        )
        protected = set(s.scalars(select(Environment.git_branch).where(Environment.project_id == project_id)))
        s.expunge_all()
    return Context(project, user, workspace, protected)


def load_target_rows(
    sessions,  # noqa: ANN001
    environment_id: str | None,
    project_id: str,
) -> tuple[Environment, Connection]:
    if not environment_id:
        raise HTTPException(409, "Choose the environment whose connection the Studio uses")
    with sessions() as s:
        env = s.get(Environment, environment_id)
        if env is None or env.project_id != project_id:
            raise HTTPException(409, "The Studio's environment no longer exists: choose another one")
        conn = s.get(Connection, env.connection_id)
        s.expunge_all()
    return env, conn


async def opened_context(request: Request, project_id: str, who: Principal) -> Context:
    """The context of a working copy that has been opened (cloned, on a branch)."""
    ctx = await asyncio.to_thread(load_context, request.app.state.sessions, project_id, who)
    if ctx.workspace is None or not (studio_of(request).root(ctx.user.id, project_id) / ".git").is_dir():
        raise HTTPException(409, "Open a branch in the Studio first")
    return ctx


def check_idle(request: Request, ctx: Context) -> None:
    """Refuse what changes or reads the whole working copy while a dbt command uses it."""
    if studio_of(request).busy(ctx.user.id, ctx.project.id):
        raise HTTPException(409, "A dbt command is running on your working copy: wait for it or cancel it")


async def dbt_target(request: Request, ctx: Context) -> Target:
    """Where and how the working copy's dbt commands run: its environment's connection, the dev schema."""
    studio = studio_of(request)
    ws = ctx.workspace
    env, conn = await asyncio.to_thread(load_target_rows, request.app.state.sessions, ws.environment_id, ctx.project.id)
    home = studio.home(ctx.user.id, ctx.project.id)
    return Target(studio.project_dir(ctx.user.id, ctx.project), home / "dbt", env, conn, ws.dev_schema)


@contextmanager
def errors() -> Iterator[None]:
    """Turn Studio errors into HTTP answers with a message a person can act on."""
    try:
        yield
    except Conflict as exc:
        raise HTTPException(409, str(exc)) from None
    except (PathError, DbtError) as exc:
        raise HTTPException(422, str(exc)) from None
    except FileNotFoundError as exc:
        raise HTTPException(404, f"File not found: {exc.args[0] if exc.args else ''}") from None
    except AccessError as exc:
        raise HTTPException(502, f"Repository access: {exc}") from None
    except RepoError as exc:
        raise HTTPException(502, f"git: {_short(str(exc))}") from None


def _short(text: str) -> str:
    lines = [line for line in text.splitlines() if line.strip()]
    return " ".join(lines[-3:])[:500]
