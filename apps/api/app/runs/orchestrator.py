"""Executes the tasks of one prepared run: one container per task attempt, with retries.

Parallel tasks share the checkout, so each writes dbt's ``target/`` and ``logs/`` to its own
folder (``target/<task>``), and its output lines are prefixed with ``[<task>]`` in the run log.
"""

from __future__ import annotations

import asyncio
import contextlib
import shutil
from pathlib import Path

from ..config import Settings
from ..runner.base import Runner, RunSpec
from .dag_executor import CANCELLED, FAILED, RUNNING, SUCCESS, execute_dag
from .execution import Prepared, Say, run_container
from .tasks_store import TaskStore

ARTIFACTS = ("run_results.json", "manifest.json")


class RunTasks:
    def __init__(
        self,
        settings: Settings,
        runner: Runner,
        store: TaskStore,
        run_id: str,
        prepared: Prepared,
        tasks: list[dict],
        cancel: asyncio.Event,
        say: Say,
    ) -> None:
        self._settings = settings
        self._runner = runner
        self._store = store
        self._run_id = run_id
        self._prepared = prepared
        self._tasks = {t["key"]: t for t in tasks}
        self._cancel = cancel
        self._say = say
        self._many = len(tasks) > 1
        self._deadline = asyncio.get_running_loop().time() + settings.run_timeout_seconds
        self.active: set[str] = set()  # runner ids of containers running now
        self.timed_out = False
        self.errors: dict[str, str] = {}

    def stopped(self) -> bool:
        return self._cancel.is_set() or self.timed_out

    def _task_say(self, key: str) -> Say:
        return (lambda line: self._say(f"[{key}] {line}")) if self._many else self._say

    async def run(self, max_parallel: int) -> dict[str, str]:
        return await execute_dag(
            {k: t["depends_on"] for k, t in self._tasks.items()},
            self._run_task,
            self._on_status,
            max_parallel,
            self.stopped,
        )

    async def _on_status(self, key: str, status: str) -> None:
        await asyncio.to_thread(self._store.set_status, self._run_id, key, status)
        if self._many and status != RUNNING:
            self._say(f"[dbtui] Task {key}: {status}")

    async def _run_task(self, key: str) -> str:
        task = self._tasks[key]
        say = self._task_say(key)
        command = task["command"]
        tries = task.get("retries", 0) + 1
        for attempt in range(1, tries + 1):
            if self.stopped():
                return CANCELLED
            runner_id = f"{self._run_id}-{key}-{attempt}"
            spec = RunSpec(
                run_id=runner_id,
                project_dir=str(self._prepared.project_dir),
                command=command,
                image=self._prepared.image,
                profiles_dir=str(self._prepared.profiles_dir),
                env={**self._prepared.env, "DBT_TARGET_PATH": f"target/{key}", "DBT_LOG_PATH": f"logs/{key}"},
            )
            of = f", attempt {attempt}/{tries}" if tries > 1 else ""
            say(f"[dbtui] dbt {' '.join(command)} ({self._prepared.image}{of})")
            self.active.add(runner_id)
            try:
                code, timed_out = await run_container(self._runner, spec, self._deadline, say, self.stopped)
            finally:
                self.active.discard(runner_id)
            self._save_artifacts(key)
            error = None if code == 0 else f"dbt {command[0]} exited with code {code}"
            if timed_out:
                error = "Timed out"
                if not self.timed_out:
                    self.timed_out = True
                    say(f"[dbtui] Timed out after {self._settings.run_timeout_seconds}s, stopping")
                    await self.stop_all()
            await asyncio.to_thread(self._store.set_attempt, self._run_id, key, attempt, code, error)
            if code == 0 and not timed_out:
                return SUCCESS
            if self._cancel.is_set():
                return CANCELLED
            self.errors[key] = error or "failed"
            if timed_out:
                return FAILED
            if attempt < tries:
                delay = task.get("retry_delay_seconds", 30)
                say(f"[dbtui] {error}: retrying in {delay}s")
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._cancel.wait(), timeout=delay)
        return FAILED

    async def stop_all(self) -> None:
        await asyncio.gather(*(self._runner.cancel(rid) for rid in list(self.active)), return_exceptions=True)

    def _save_artifacts(self, key: str) -> None:
        """Keep dbt's run_results.json and manifest.json per task, and the latest at the top."""
        target = Path(self._prepared.project_dir) / "target" / key
        dest = self._settings.artifacts_path / self._run_id
        for name in ARTIFACTS:
            if (target / name).is_file():
                (dest / key).mkdir(parents=True, exist_ok=True)
                shutil.copy2(target / name, dest / key / name)
                shutil.copy2(target / name, dest / name)
