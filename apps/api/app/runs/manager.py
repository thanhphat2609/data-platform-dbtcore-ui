"""RunManager: takes queued runs to completion.

One manager per API process. A run goes queued -> running -> success | failed | cancelled.
A run checks out its code once (execution.py), then executes its tasks as a DAG, one container
per task, independent tasks in parallel (orchestrator.py, dag_executor.py).
Runs of one job wait for each other (pull request runs excepted), so they never overlap.
Its output (git checkout + dbt) is appended to one log file, which is what the log endpoint
follows, so a reader can reconnect at any time and replay from the start.
"""

from __future__ import annotations

import asyncio
import collections
import contextlib
import logging
import shutil
from collections.abc import AsyncIterator, Awaitable, Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ..config import Settings
from ..connections.secrets import SecretBox
from ..db.models import Connection, Environment, Project, Run
from ..runner.base import Runner, RunStatus
from .dag_executor import overall
from .execution import PrepareError, prepare
from .orchestrator import RunTasks
from .tasks_store import TaskStore, load_tasks

log = logging.getLogger("dbtui.runs")
Listener = Callable[[str], Awaitable[None]]


def _now() -> datetime:
    return datetime.now(UTC)


class RunManager:
    def __init__(
        self,
        settings: Settings,
        runner: Runner,
        sessions: sessionmaker[Session],
        github=None,  # noqa: ANN001  GitHubApp or None
    ) -> None:
        self._settings = settings
        self._github = github  # GitHubApp or None: installation tokens for "github_app" projects
        self._secrets = SecretBox(settings.secret_key)
        self._runner = runner
        self._sessions = sessions
        self._slots = asyncio.Semaphore(settings.max_concurrent_runs)
        self._store = TaskStore(sessions)
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._cancel: dict[str, asyncio.Event] = {}
        self._executing: dict[str, RunTasks] = {}
        # Runs of one job take turns in the order they were submitted (pull request runs excepted).
        self._turns: dict[str, collections.deque[asyncio.Event]] = {}
        self._admission = asyncio.Lock()  # runs join their job's line in submit order
        self._stopping: set[asyncio.Task[None]] = set()
        # Called with the run id when a run is queued, starts and finishes (GitHub checks,
        # jobs that run after this one).
        self._listeners: list[Listener] = []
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
        self._store.cancel_unfinished(ids, "Interrupted: the API restarted")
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

    def add_listener(self, listener: Listener) -> None:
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
        self._cancel[run_id] = asyncio.Event()
        task = asyncio.get_running_loop().create_task(self._execute(run_id), name=f"run-{run_id}")
        self._tasks[run_id] = task
        task.add_done_callback(lambda _t: (self._tasks.pop(run_id, None), self._cancel.pop(run_id, None)))
        self._notify(run_id)

    async def cancel(self, run_id: str) -> bool:
        """Request cancellation. Returns False if the run is not active in this process."""
        if run_id not in self._tasks:
            return False
        self._cancel[run_id].set()
        executing = self._executing.get(run_id)
        if executing:
            # Stopping can take a while (an image pull, docker stop's grace period), so it runs
            # in the background and the caller returns at once.
            task = asyncio.get_running_loop().create_task(executing.stop_all())
            self._stopping.add(task)
            task.add_done_callback(self._stopping.discard)
        return True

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

    def _load(self, run_id: str) -> tuple[Run, Environment, Project, Connection]:
        with self._sessions() as s:
            return tuple(
                s.execute(
                    select(Run, Environment, Project, Connection)
                    .join(Environment, Run.environment_id == Environment.id)
                    .join(Project, Environment.project_id == Project.id)
                    .join(Connection, Environment.connection_id == Connection.id)
                    .where(Run.id == run_id)
                ).one()
            )

    def _join_line(self, run: Run) -> asyncio.Event | None:
        """Queue behind earlier runs of the same job; the event is set when it is this run's turn."""
        if not run.job_id or run.pull_request:
            return None
        line = self._turns.setdefault(run.job_id, collections.deque())
        turn = asyncio.Event()
        line.append(turn)
        if len(line) == 1:
            turn.set()
        return turn

    def _leave_line(self, job_id: str, turn: asyncio.Event) -> None:
        line = self._turns[job_id]
        line.remove(turn)
        if line:
            line[0].set()
        else:
            del self._turns[job_id]

    async def _execute(self, run_id: str) -> None:
        self._settings.logs_path.mkdir(parents=True, exist_ok=True)
        run_dir = self._settings.workspace_path / run_id  # repo/ + profiles/, deleted afterwards
        with self.log_path(run_id).open("a", encoding="utf-8") as out:

            def say(line: str) -> None:
                out.write(line + "\n")
                out.flush()

            turn: asyncio.Event | None = None
            try:
                async with self._admission:
                    rows = await asyncio.to_thread(self._load, run_id)
                    job_id, turn = rows[0].job_id, self._join_line(rows[0])
                if turn and not turn.is_set():
                    say("[dbtui] Waiting for the job's previous run to finish")
                    await _either(turn, self._cancel[run_id])
                async with self._slots if not self._cancel[run_id].is_set() else contextlib.nullcontext():
                    if self._cancel[run_id].is_set():
                        await asyncio.to_thread(self._finish, run_id, RunStatus.CANCELLED)
                        say("[dbtui] Cancelled before it started")
                        return
                    await asyncio.to_thread(self._set, run_id, status=RunStatus.RUNNING, started_at=_now())
                    self._notify(run_id)
                    await self._run(run_id, await asyncio.to_thread(self._load, run_id), run_dir, say)
            except Exception as exc:  # anything unexpected ends the run as failed, never hangs it
                log.exception("run %s crashed", run_id)
                say(f"[dbtui] Internal error: {exc}")
                await asyncio.to_thread(self._finish, run_id, RunStatus.FAILED, error=f"Internal error: {exc}")
            finally:
                if turn:
                    self._leave_line(job_id, turn)
                self._executing.pop(run_id, None)
                shutil.rmtree(run_dir, ignore_errors=True)
                self._notify(run_id)  # the final status is stored by now

    def _finish(self, run_id: str, status: RunStatus, **values: object) -> None:
        self._set(run_id, status=status, finished_at=_now(), **values)
        self._store.cancel_unfinished([run_id], "The run ended before this task ran")

    async def _run(self, run_id: str, rows: tuple, run_dir: Path, say) -> None:  # noqa: ANN001
        run = rows[0]
        tasks = await asyncio.to_thread(self._store.ensure, run_id, run.steps or [run.command])
        try:
            prepared = await prepare(self._settings, self._secrets, self._github, rows, run_dir, say)
        except PrepareError as exc:
            say(f"[dbtui] {exc.detail}")
            await asyncio.to_thread(self._finish, run_id, RunStatus.FAILED, error=str(exc))
            return
        await asyncio.to_thread(self._set, run_id, git_sha=prepared.sha)
        if self._cancel[run_id].is_set():  # cancelled while cloning
            say("[dbtui] Cancelled")
            await asyncio.to_thread(self._finish, run_id, RunStatus.CANCELLED)
            return

        if prepared.has_packages and not any(t["command"][0] == "deps" for t in tasks):
            say("[dbtui] Project has packages: running dbt deps first")
            roots = [t["key"] for t in tasks if not t["depends_on"]]
            await asyncio.to_thread(self._store.add_auto_deps, run_id, roots)
            tasks = await asyncio.to_thread(self._store.ensure, run_id)
        if len(tasks) > 1:
            say(f"[dbtui] {len(tasks)} tasks, up to {run.max_parallel} at a time")

        executing = RunTasks(
            self._settings, self._runner, self._store, run_id, prepared, tasks, self._cancel[run_id], say
        )
        self._executing[run_id] = executing
        statuses = await executing.run(max(1, run.max_parallel))
        status, error = RunStatus(overall(statuses)), None
        if executing.timed_out:
            status, error = RunStatus.FAILED, "Timed out"
        elif status == RunStatus.FAILED:
            failed = [k for k, v in statuses.items() if v == "failed"]
            error = executing.errors.get(failed[0], "failed") if failed else "failed"
            if len(tasks) > 1:
                error += f" (task {', '.join(failed)})"
        elif self._cancel[run_id].is_set() and status == RunStatus.SUCCESS:
            # A cancel that arrives after the last task finished does not undo a successful run.
            say("[dbtui] Cancel requested, but dbt had already finished")
        exit_code = 0 if status == RunStatus.SUCCESS else await asyncio.to_thread(self._last_exit_code, run_id)
        say(f"[dbtui] Finished: {status}")
        await asyncio.to_thread(self._finish, run_id, status, exit_code=exit_code, error=error)

    def _last_exit_code(self, run_id: str) -> int | None:
        with self._sessions() as s:
            codes = [t.exit_code for t in load_tasks(s, run_id) if t.exit_code not in (None, 0)]
            return codes[-1] if codes else None


async def _either(*events: asyncio.Event) -> None:
    """Wait until one of the events is set."""
    waits = [asyncio.ensure_future(e.wait()) for e in events]
    try:
        await asyncio.wait(waits, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for w in waits:
            w.cancel()
