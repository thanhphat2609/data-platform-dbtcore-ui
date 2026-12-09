"""RunManager: takes queued runs to completion.

One manager per API process. A run goes queued -> running -> success | failed | cancelled.
A run executes its steps (dbt commands) in order, one container each, in one checkout,
and stops at the first step that fails.
Its output (git checkout + dbt) is appended to one log file, which is what the log endpoint
follows, so a reader can reconnect at any time and replay from the start.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ..config import Settings
from ..connections.adapters import get_adapter
from ..connections.profiles import ProfileError, build_profiles, read_profile_name, write_profiles
from ..connections.secrets import SecretBox, SecretsUnavailable
from ..db.models import Connection, Environment, Project, Run
from ..git.access import AccessError, resolve_access
from ..runner.base import Runner, RunSpec, RunStatus
from .checkout import CheckoutError, Git

log = logging.getLogger("dbtui.runs")

ARTIFACTS = ("run_results.json", "manifest.json")
PACKAGE_FILES = ("packages.yml", "dependencies.yml")


def _now() -> datetime:
    return datetime.now(UTC)


class RunManager:
    def __init__(self, settings: Settings, runner: Runner, sessions: sessionmaker[Session], github=None) -> None:  # noqa: ANN001
        self._settings = settings
        self._github = github  # GitHubApp or None: installation tokens for "github_app" projects
        self._secrets = SecretBox(settings.secret_key)
        self._runner = runner
        self._sessions = sessions
        self._slots = asyncio.Semaphore(settings.max_concurrent_runs)
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._cancel_requested: set[str] = set()
        self._stopping: set[asyncio.Task[None]] = set()
        # Called with the run id when a run is queued, starts and finishes (GitHub checks).
        self._listeners: list[Callable[[str], Awaitable[None]]] = []
        self._notifying: set[asyncio.Task[None]] = set()

    # ---- lifecycle -------------------------------------------------------------------------

    def recover_interrupted(self) -> list[str]:
        """Runs left queued/running by a previous process can't be resumed: mark them failed.
        Returns their ids (to update GitHub checks once the loop runs)."""
        active = [RunStatus.QUEUED, RunStatus.RUNNING]
        with self._sessions.begin() as s:
            ids = list(s.scalars(select(Run.id).where(Run.status.in_(active))))
            if ids:
                s.execute(
                    update(Run)
                    .where(Run.id.in_(ids), Run.status.in_(active))
                    .values(status=RunStatus.FAILED, error="Interrupted: the API restarted", finished_at=_now())
                )
            return ids

    def notify(self, run_ids: list[str]) -> None:
        """Tell listeners about runs changed outside the manager (e.g. recovered ones)."""
        for run_id in run_ids:
            self._notify(run_id)

    async def shutdown(self) -> None:
        for run_id in list(self._tasks):
            await self.cancel(run_id)
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)
        if self._notifying:  # let final status updates reach GitHub, briefly
            await asyncio.wait(set(self._notifying), timeout=10)

    def add_listener(self, listener: Callable[[str], Awaitable[None]]) -> None:
        self._listeners.append(listener)

    def _notify(self, run_id: str) -> None:
        for listener in self._listeners:
            task = asyncio.get_running_loop().create_task(listener(run_id))
            self._notifying.add(task)
            task.add_done_callback(self._notifying.discard)

    # ---- public API ------------------------------------------------------------------------

    def log_path(self, run_id: str) -> Path:
        return self._settings.logs_path / f"{run_id}.log"

    def submit(self, run_id: str) -> None:
        """Start a queued run. Must be called from the event loop (an async endpoint)."""
        task = asyncio.get_running_loop().create_task(self._execute(run_id), name=f"run-{run_id}")
        self._tasks[run_id] = task
        task.add_done_callback(lambda _t: self._tasks.pop(run_id, None))
        self._notify(run_id)

    async def cancel(self, run_id: str) -> bool:
        """Request cancellation. Returns False if the run is not active in this process."""
        if run_id not in self._tasks:
            return False
        self._cancel_requested.add(run_id)
        self._stop_container(run_id)  # no-op if the container has not started yet
        return True

    def _stop_container(self, run_id: str) -> None:
        # Stopping can take a while (an image pull, docker stop's grace period), so it runs in
        # the background and the caller returns at once.
        task = asyncio.get_running_loop().create_task(self._runner.cancel(run_id))
        self._stopping.add(task)
        task.add_done_callback(self._stopping.discard)

    async def wait(self, run_id: str) -> None:
        task = self._tasks.get(run_id)
        if task:
            await asyncio.shield(task)

    async def follow_logs(self, run_id: str, poll_seconds: float = 0.5) -> AsyncIterator[str]:
        """Yield the run's log lines from the start, then new ones until the run ends."""
        path = self.log_path(run_id)
        offset, partial = 0, ""
        while True:
            active = run_id in self._tasks
            if path.exists():
                with path.open("r", encoding="utf-8", errors="replace") as f:
                    f.seek(offset)
                    chunk = f.read()
                    offset = f.tell()
                lines = (partial + chunk).split("\n")
                partial = lines.pop()  # keep an unfinished last line for the next read
                for line in lines:
                    yield line
            if not active:
                if partial:
                    yield partial
                return
            await asyncio.sleep(poll_seconds)

    # ---- the work --------------------------------------------------------------------------

    def _set(self, run_id: str, **values: object) -> None:
        with self._sessions.begin() as s:
            s.execute(update(Run).where(Run.id == run_id).values(**values))

    async def _execute(self, run_id: str) -> None:
        self._settings.logs_path.mkdir(parents=True, exist_ok=True)
        run_dir = self._settings.workspace_path / run_id  # repo/ + profiles/, deleted afterwards
        with self.log_path(run_id).open("a", encoding="utf-8") as out:

            def say(line: str) -> None:
                out.write(line + "\n")
                out.flush()

            try:
                async with self._slots:
                    if run_id in self._cancel_requested:
                        await asyncio.to_thread(self._set, run_id, status=RunStatus.CANCELLED, finished_at=_now())
                        say("[dbtui] Cancelled before it started")
                        return
                    await asyncio.to_thread(self._set, run_id, status=RunStatus.RUNNING, started_at=_now())
                    self._notify(run_id)
                    await self._run(run_id, run_dir, say)
            except Exception as exc:  # anything unexpected ends the run as failed, never hangs it
                log.exception("run %s crashed", run_id)
                say(f"[dbtui] Internal error: {exc}")
                await asyncio.to_thread(
                    self._set, run_id, status=RunStatus.FAILED, error=f"Internal error: {exc}", finished_at=_now()
                )
            finally:
                self._cancel_requested.discard(run_id)
                shutil.rmtree(run_dir, ignore_errors=True)
                self._notify(run_id)  # the final status is stored by now

    def _fail(self, run_id: str, error: str) -> None:
        self._set(run_id, status=RunStatus.FAILED, error=error, finished_at=_now())

    async def _run(self, run_id: str, run_dir: Path, say) -> None:  # noqa: ANN001
        with self._sessions() as s:
            run, env, project, conn = s.execute(
                select(Run, Environment, Project, Connection)
                .join(Environment, Run.environment_id == Environment.id)
                .join(Project, Environment.project_id == Project.id)
                .join(Connection, Environment.connection_id == Connection.id)
                .where(Run.id == run_id)
            ).one()

        checkout_dir = run_dir / "repo"
        say(f"[dbtui] Environment '{env.name}' of project '{project.name}', connection '{conn.name}'")
        if run.pull_request:
            say(f"[dbtui] Pull request #{run.pull_request} into {run.git_branch}")
        what = run.requested_sha[:12] if run.requested_sha else run.git_branch
        say(f"[dbtui] Cloning {project.git_url} ({what})")
        try:
            access = await resolve_access(project, self._secrets, self._github)
            async with Git(project.git_url, access, run_dir, self._settings.known_hosts_path) as git:
                sha = await git.clone(checkout_dir, run.git_branch, run.requested_sha, run.pull_request)
        except AccessError as exc:
            say(f"[dbtui] Repository access: {exc}")
            await asyncio.to_thread(self._fail, run_id, "Repository access failed")
            return
        except CheckoutError as exc:
            say(f"[dbtui] Checkout failed: {exc}")
            await asyncio.to_thread(self._fail, run_id, "Checkout failed")
            return
        say(f"[dbtui] Checked out {sha[:12]}")
        await asyncio.to_thread(self._set, run_id, git_sha=sha)

        project_dir = checkout_dir / project.subdir if project.subdir else checkout_dir
        if not (project_dir / "dbt_project.yml").is_file():
            say(f"[dbtui] No dbt_project.yml in '{project.subdir or '.'}'")
            await asyncio.to_thread(self._fail, run_id, "dbt_project.yml not found")
            return

        try:
            adapter = get_adapter(conn.adapter)
            profile_name = read_profile_name(project_dir)
            secrets = self._secrets.decrypt(conn.secrets_encrypted)
        except (ValueError, ProfileError, SecretsUnavailable) as exc:
            say(f"[dbtui] {exc}")
            await asyncio.to_thread(self._fail, run_id, str(exc))
            return
        schema = run.target_schema or env.target_schema  # pull request runs have their own
        profiles_text, secret_env = build_profiles(
            profile_name, env.name, adapter, conn.config, secrets, schema, env.threads
        )
        profiles_dir = run_dir / "profiles"
        write_profiles(profiles_dir, profiles_text)
        say(f"[dbtui] Using profile '{profile_name}', target '{env.name}', schema '{schema}'")
        image = self._settings.image_overrides.get(adapter.type, adapter.default_image)

        if run_id in self._cancel_requested:  # cancelled while cloning
            say("[dbtui] Cancelled")
            await asyncio.to_thread(self._set, run_id, status=RunStatus.CANCELLED, finished_at=_now())
            return

        steps = [list(step) for step in (run.steps or [run.command])]
        if any((project_dir / f).is_file() for f in PACKAGE_FILES) and steps[0][0] != "deps":
            say("[dbtui] Project has packages: running dbt deps first")
            steps.insert(0, ["deps"])

        passthrough = {n: os.environ[n] for n in self._settings.passthrough_names if n in os.environ}
        deadline = asyncio.get_running_loop().time() + self._settings.run_timeout_seconds
        exit_code: int | None = None
        status, error = RunStatus.SUCCESS, None
        for number, step in enumerate(steps, start=1):
            if run_id in self._cancel_requested:
                status = RunStatus.CANCELLED
                break
            spec = RunSpec(
                run_id=run_id,
                project_dir=str(project_dir),
                command=step,
                image=image,
                profiles_dir=str(profiles_dir),
                env={**passthrough, **secret_env},
            )
            say(f"[dbtui] Step {number}/{len(steps)}: dbt {' '.join(step)} ({image})")
            exit_code, timed_out = await self._run_step(spec, deadline, say)
            if timed_out:
                status, error = RunStatus.FAILED, "Timed out"
                break
            if exit_code != 0:
                if run_id in self._cancel_requested:
                    status = RunStatus.CANCELLED
                else:
                    where = f" (step {number} of {len(steps)})" if len(steps) > 1 else ""
                    status, error = RunStatus.FAILED, f"dbt {step[0]} exited with code {exit_code}{where}"
                    if number < len(steps):
                        say(f"[dbtui] Step {number} failed: skipping the remaining {len(steps) - number} step(s)")
                break
        else:
            # A cancel that arrives after the last step finished does not undo a successful run.
            if run_id in self._cancel_requested:
                say("[dbtui] Cancel requested, but dbt had already finished")

        self._save_artifacts(run_id, project_dir)
        say(f"[dbtui] Finished: {status}")
        await asyncio.to_thread(self._set, run_id, status=status, exit_code=exit_code, error=error, finished_at=_now())

    async def _run_step(self, spec: RunSpec, deadline: float, say) -> tuple[int, bool]:  # noqa: ANN001
        """Run one dbt command in its own container. Returns (exit code, timed out)."""
        run_id = spec.run_id
        await self._runner.start(spec)
        if run_id in self._cancel_requested:  # cancel arrived while the container was starting
            self._stop_container(run_id)

        async def pump() -> None:
            async for line in self._runner.logs(run_id):
                say(line)

        # Output is drained in its own task until the process ends, even after a timeout:
        # an unread pipe could otherwise block the docker CLI and the run would never finish.
        pump_task = asyncio.create_task(pump())
        remaining = max(0.0, deadline - asyncio.get_running_loop().time())
        done, _ = await asyncio.wait({pump_task}, timeout=remaining)
        timed_out = not done
        if timed_out:
            say(f"[dbtui] Timed out after {self._settings.run_timeout_seconds}s, stopping")
            await self._runner.cancel(run_id)
            await pump_task
        result = await self._runner.wait(run_id)
        return result.exit_code, timed_out

    def _save_artifacts(self, run_id: str, project_dir: Path) -> None:
        """Keep dbt's run_results.json and manifest.json; the checkout itself is deleted."""
        target = project_dir / "target"
        dest = self._settings.artifacts_path / run_id
        for name in ARTIFACTS:
            if (target / name).is_file():
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copy2(target / name, dest / name)
