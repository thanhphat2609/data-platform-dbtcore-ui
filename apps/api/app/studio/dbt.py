"""Compile and preview in the Studio: one dbt command in its own container, on the person's working copy.

The container is started through the same ``Runner`` as runs and gets a generated profiles.yml whose
secrets are env_var() references (ADR 0005). The schema is the person's own development schema, so a
preview never reads or writes another environment's tables by accident.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from ..config import Settings
from ..connections.adapters import get_adapter
from ..connections.profiles import ProfileError, build_profiles, read_profile_name, write_profiles
from ..connections.secrets import SecretBox, SecretsUnavailable
from ..db.models import Connection, Environment
from ..runner.base import Runner, RunSpec
from ..runs.execution import PACKAGE_FILES, Say, run_container
from .events import Outcome, read_events

MAX_LINES = 5000
MAX_INLINE = 100_000
# A query that ends with its own LIMIT: dbt show would add a second one after it, which is invalid SQL.
_OWN_LIMIT = re.compile(r"\blimit\s+\d+(\s+offset\s+\d+)?$", re.IGNORECASE)


class DbtError(Exception):
    pass


@dataclass(frozen=True)
class Target:
    """Where a Studio command runs: the working copy's dbt project and the warehouse it uses."""

    project_dir: Path
    scratch: Path  # outside the working copy; holds profiles.yml for one command
    environment: Environment
    connection: Connection
    schema: str


def strip_end(sql: str) -> str:
    """The query without trailing whitespace, semicolons and comments: dbt adds its own clauses after it."""
    while True:
        before = sql
        sql = sql.rstrip().rstrip(";").rstrip()
        if sql.endswith("*/") and (start := sql.rfind("/*")) != -1:
            sql = sql[:start]
        line_start = sql.rfind("\n") + 1
        comment = sql.find("--", line_start)
        if comment != -1 and "'" not in sql[line_start:comment]:  # not a `--` inside a string literal
            sql = sql[:comment]
        if sql == before:
            return sql


def preview_limit_args(sql: str, limit: int) -> list[str]:
    """``dbt show`` arguments for the row limit. A query with its own LIMIT keeps it (``--limit -1``: add none)."""
    own = bool(_OWN_LIMIT.search(strip_end(sql)))
    return ["--limit", "-1" if own else str(limit), "--output", "json"]


def select_args(project_dir: Path, repo_root: Path, path: str | None, sql: str | None) -> list[str]:
    """dbt arguments that pick what to compile or preview: a file of the project, or inline SQL."""
    if sql is not None:
        if not sql.strip():
            raise DbtError("Write a query first")
        if len(sql) > MAX_INLINE:
            raise DbtError("The query is too long")
        return ["--inline", strip_end(sql)]
    if not path:
        raise DbtError("Choose a file or write a query")
    full = (repo_root / path).resolve()
    if not full.is_relative_to(project_dir.resolve()) or full.suffix != ".sql":
        raise DbtError("Only .sql files of the dbt project can be compiled or previewed")
    rel = full.relative_to(project_dir.resolve()).as_posix()
    # Tests attached to the model are not selected (dbt would run them before a preview).
    return ["--select", f"path:{rel}", "--indirect-selection", "empty"]


class StudioDbt:
    def __init__(self, settings: Settings, runner: Runner, max_parallel: int = 4) -> None:
        self._settings = settings
        self._runner = runner
        self._secrets = SecretBox(settings.secret_key)
        self._slots = asyncio.Semaphore(max_parallel)

    def _prepare(self, target: Target, profiles_dir: Path) -> tuple[str, dict[str, str]]:
        if not (target.project_dir / "dbt_project.yml").is_file():
            raise DbtError("dbt_project.yml not found in the project folder")
        try:
            adapter = get_adapter(target.connection.adapter)
            profile_name = read_profile_name(target.project_dir)
            decrypted = self._secrets.decrypt(target.connection.secrets_encrypted)
        except (ValueError, ProfileError, SecretsUnavailable) as exc:
            raise DbtError(str(exc)) from None
        env = target.environment
        text, secret_env = build_profiles(
            profile_name, env.name, adapter, target.connection.config, decrypted, target.schema, env.threads
        )
        write_profiles(profiles_dir, text)
        names = self._settings.passthrough_names
        passthrough = {n: os.environ[n] for n in names if n in os.environ}
        image = self._settings.image_overrides.get(adapter.type, adapter.default_image)
        return image, {**passthrough, **secret_env}

    async def run(self, target: Target, command: list[str], timeout: float) -> Outcome:
        """Run ``dbt --log-format json <command>``; installs packages first if the project needs them."""
        async with self._slots:
            work = target.scratch / uuid4().hex[:12]
            try:
                image, env = self._prepare(target, work / "profiles")
                deadline = asyncio.get_running_loop().time() + timeout
                if self._needs_deps(target.project_dir):
                    deps = await self._one(target, work, image, env, ["deps"], deadline)
                    if not deps.ok:
                        deps.errors = deps.errors or ["dbt deps failed"]
                        return deps
                return await self._one(target, work, image, env, command, deadline)
            finally:
                shutil.rmtree(work, ignore_errors=True)

    @staticmethod
    def _needs_deps(project_dir: Path) -> bool:
        has_packages = any((project_dir / f).is_file() for f in PACKAGE_FILES)
        return has_packages and not (project_dir / "dbt_packages").is_dir()

    async def stream(
        self, target: Target, command: list[str], say: Say, cancel: asyncio.Event, timeout: float
    ) -> tuple[int | None, str | None]:
        """Run ``dbt <command>`` with its output to ``say`` (the terminal). Returns (exit code, error)."""
        async with self._slots:
            work = target.scratch / uuid4().hex[:12]
            try:
                image, env = self._prepare(target, work / "profiles")
                deadline = asyncio.get_running_loop().time() + timeout
                first = [["deps"]] if self._needs_deps(target.project_dir) and command[0] != "deps" else []
                if first:
                    say("[dbtui] The project has packages: running dbt deps first")
                for cmd in [*first, command]:
                    code, timed_out = await self._container(target, work, image, env, cmd, deadline, say, cancel)
                    if timed_out:
                        return code, "Timed out"
                    if cancel.is_set():
                        return code, "Cancelled"
                    if code != 0:
                        return code, f"dbt {cmd[0]} exited with code {code}"
                return 0, None
            finally:
                shutil.rmtree(work, ignore_errors=True)

    async def _container(  # noqa: PLR0913
        self,
        target: Target,
        work: Path,
        image: str,
        env: dict[str, str],
        command: list[str],
        deadline: float,
        say: Say,
        cancel: asyncio.Event | None = None,
    ) -> tuple[int, bool]:
        spec = RunSpec(
            run_id=f"studio-{uuid4().hex[:12]}",
            project_dir=str(target.project_dir),
            command=command,
            image=image,
            profiles_dir=str(work / "profiles"),
            env=env,
        )
        stop = asyncio.Event() if cancel is None else cancel

        async def watch() -> None:  # a cancel while dbt runs stops its container
            await stop.wait()
            await self._runner.cancel(spec.run_id)

        watcher = asyncio.create_task(watch())
        try:
            return await run_container(self._runner, spec, deadline, say, stop.is_set)
        finally:
            watcher.cancel()

    async def _one(
        self, target: Target, work: Path, image: str, env: dict[str, str], command: list[str], deadline: float
    ) -> Outcome:
        lines: list[str] = []

        def say(line: str) -> None:
            if len(lines) < MAX_LINES:
                lines.append(line)

        json_command = ["--log-format", "json", *command]
        code, timed_out = await self._container(target, work, image, env, json_command, deadline, say)
        outcome = read_events(lines)
        outcome.ok = code == 0 and not timed_out
        if timed_out:
            outcome.errors.append("Timed out")
        elif code != 0 and not outcome.errors:
            outcome.errors.append(f"dbt exited with code {code}")
        return outcome
