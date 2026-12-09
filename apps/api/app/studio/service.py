"""The Studio: each person's working copy of a project, and what they can do with it.

Working copies live in ``workspace_path/studio/<user>/<project>/repo`` (the same disk as run checkouts,
which the Docker host must see at the same path). One lock per working copy keeps git and dbt from
stepping on each other when a person clicks twice.
"""

from __future__ import annotations

import asyncio
import re
import shutil
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from ..config import Settings
from ..connections.secrets import SecretBox
from ..db.models import Project, User
from ..git.access import AccessError, resolve_access
from ..runner.base import Runner
from .dbt import StudioDbt
from .repo import WorkingCopy

SCHEMA_CHARS = re.compile(r"[^a-z0-9_]+")


def default_dev_schema(email: str) -> str:
    """dbt_<name> from the email's local part, like dbt Cloud's development schemas."""
    name = SCHEMA_CHARS.sub("_", email.split("@", 1)[0].lower()).strip("_") or "dev"
    return f"dbt_{name}"[:63]


def check_schema(schema: str) -> str:
    schema = schema.strip()
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,62}", schema):
        raise ValueError("Use letters, digits and '_' for the schema (up to 63), starting with a letter or '_'")
    return schema


class Studio:
    def __init__(self, settings: Settings, runner: Runner, github=None) -> None:  # noqa: ANN001
        self.settings = settings
        self.github = github
        self.dbt = StudioDbt(settings, runner)
        self._secrets = SecretBox(settings.secret_key)
        self._locks: dict[str, asyncio.Lock] = {}

    def home(self, user_id: str, project_id: str) -> Path:
        return self.settings.workspace_path / "studio" / user_id / project_id

    def root(self, user_id: str, project_id: str) -> Path:
        return self.home(user_id, project_id) / "repo"

    def project_dir(self, user_id: str, project: Project) -> Path:
        root = self.root(user_id, project.id)
        return root / project.subdir if project.subdir else root

    def forget_project(self, project_id: str) -> None:
        """Delete everyone's working copy of a deleted project."""
        base = self.settings.workspace_path / "studio"
        if base.is_dir():
            for user_dir in base.iterdir():
                shutil.rmtree(user_dir / project_id, ignore_errors=True)

    def lock(self, user_id: str, project_id: str) -> asyncio.Lock:
        return self._locks.setdefault(f"{user_id}/{project_id}", asyncio.Lock())

    def dbt_lock(self, user_id: str, project_id: str) -> asyncio.Lock:
        """One dbt command at a time per working copy: they share its target/ folder."""
        return self.lock(user_id, project_id + ":dbt")

    def busy(self, user_id: str, project_id: str) -> bool:
        """A dbt command (the terminal's, or a compile) is using the working copy."""
        return self.dbt_lock(user_id, project_id).locked()

    @asynccontextmanager
    async def copy(self, project: Project, user: User) -> AsyncIterator[WorkingCopy]:
        """The person's working copy, with git credentials for this one operation."""
        access = await resolve_access(project, self._secrets, self.github)
        root = self.root(user.id, project.id)
        async with WorkingCopy(root, project.git_url, access, self.settings.known_hosts_path) as wc:
            wc.author = (user.name or user.email, user.email)
            yield wc


__all__ = ["AccessError", "Studio", "check_schema", "default_dev_schema"]
