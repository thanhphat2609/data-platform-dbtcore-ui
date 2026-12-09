"""The Studio terminal: dbt commands someone runs on their working copy, one at a time.

Each command runs in the background in its own container (StudioDbt.stream), with its output in
``logs/studio/<id>.log`` so the browser can follow it, leave, and come back. Its row in
``studio_commands`` records what ran, on which branch and schema, and how it ended.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from ..db.models import StudioCommand
from ..runs.logfile import follow_file
from .dbt import StudioDbt, Target

log = logging.getLogger("dbtui.studio")
ACTIVE = ("running",)


class Terminal:
    def __init__(self, logs_dir: Path, sessions: sessionmaker[Session], dbt: StudioDbt, timeout: float) -> None:
        self._dir = logs_dir / "studio"
        self._sessions = sessions
        self._dbt = dbt
        self._timeout = timeout
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._cancel: dict[str, asyncio.Event] = {}

    def log_path(self, command_id: str) -> Path:
        return self._dir / f"{command_id}.log"

    def active(self, command_id: str) -> bool:
        return command_id in self._tasks

    def recover_interrupted(self) -> None:
        """Commands left running by a previous process cannot be resumed."""
        with self._sessions.begin() as s:
            s.execute(
                update(StudioCommand)
                .where(StudioCommand.status.in_(ACTIVE))
                .values(status="failed", error="Interrupted: the API restarted", finished_at=datetime.now(UTC))
            )

    def start(self, command_id: str, target: Target, command: list[str], lock: asyncio.Lock) -> None:
        """Run in the background. ``lock`` (the working copy's dbt lock) is already held: released at the end."""
        self._cancel[command_id] = asyncio.Event()
        task = asyncio.get_running_loop().create_task(self._run(command_id, target, command, lock))
        self._tasks[command_id] = task

        def done(_t: asyncio.Task[None]) -> None:
            self._tasks.pop(command_id, None)
            self._cancel.pop(command_id, None)

        task.add_done_callback(done)

    def cancel(self, command_id: str) -> bool:
        event = self._cancel.get(command_id)
        if event is None:
            return False
        event.set()
        return True

    async def follow(self, command_id: str) -> AsyncIterator[str]:
        async for line in follow_file(self.log_path(command_id), lambda: self.active(command_id)):
            yield line

    async def shutdown(self) -> None:
        for event in self._cancel.values():
            event.set()
        if self._tasks:
            await asyncio.gather(*self._tasks.values(), return_exceptions=True)

    async def _run(self, command_id: str, target: Target, command: list[str], lock: asyncio.Lock) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        code, error = None, None
        try:
            with self.log_path(command_id).open("a", encoding="utf-8") as out:

                def say(line: str) -> None:
                    out.write(line + "\n")
                    out.flush()

                say(f"$ dbt {' '.join(command)}")
                say(f"[dbtui] Schema {target.schema}, connection of environment '{target.environment.name}'")
                try:
                    code, error = await self._dbt.stream(target, command, say, self._cancel[command_id], self._timeout)
                except Exception as exc:  # anything unexpected ends the command as failed, never hangs it
                    log.exception("studio command %s crashed", command_id)
                    error = str(exc) or type(exc).__name__
                say(f"[dbtui] {'Finished' if error is None else error}")
        finally:
            lock.release()
            status = "success" if error is None else "cancelled" if error == "Cancelled" else "failed"
            await asyncio.to_thread(self._finish, command_id, status, code, error)

    def _finish(self, command_id: str, status: str, code: int | None, error: str | None) -> None:
        with self._sessions.begin() as s:
            s.execute(
                update(StudioCommand)
                .where(StudioCommand.id == command_id)
                .values(status=status, exit_code=code, error=error, finished_at=datetime.now(UTC))
            )
