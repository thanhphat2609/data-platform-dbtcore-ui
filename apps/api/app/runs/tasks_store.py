"""The ``run_tasks`` rows of a run: created with the run, updated as its tasks execute."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ..db.models import RunTask
from ..jobs.dag import AUTO_DEPS_KEY, tasks_from_steps
from .dag_executor import FINISHED, PENDING, RUNNING


def _now() -> datetime:
    return datetime.now(UTC)


def add_tasks(s: Session, run_id: str, tasks: list[dict]) -> None:
    for position, task in enumerate(tasks):
        s.add(
            RunTask(
                run_id=run_id,
                position=position,
                key=task["key"],
                command=list(task["command"]),
                depends_on=list(task["depends_on"]),
                retries=task.get("retries", 0),
                retry_delay_seconds=task.get("retry_delay_seconds", 30),
                status=PENDING,
            )
        )


def load_tasks(s: Session, run_id: str) -> list[RunTask]:
    return list(s.scalars(select(RunTask).where(RunTask.run_id == run_id).order_by(RunTask.position)))


def tasks_of_runs(s: Session, run_ids: list[str]) -> dict[str, list[RunTask]]:
    out: dict[str, list[RunTask]] = {run_id: [] for run_id in run_ids}
    if run_ids:
        q = select(RunTask).where(RunTask.run_id.in_(run_ids)).order_by(RunTask.run_id, RunTask.position)
        for task in s.scalars(q):
            out[task.run_id].append(task)
    return out


class TaskStore:
    """Writes from the run manager (called through ``asyncio.to_thread``)."""

    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def ensure(self, run_id: str, steps: list[list[str]] | None = None) -> list[dict]:
        """The run's tasks as dicts; runs from before task DAGs get a chain built from their steps."""
        with self._sessions.begin() as s:
            rows = load_tasks(s, run_id)
            if not rows and steps:
                add_tasks(s, run_id, tasks_from_steps(steps))
                s.flush()
                rows = load_tasks(s, run_id)
            return [
                {
                    "key": t.key,
                    "command": t.command,
                    "depends_on": t.depends_on,
                    "retries": t.retries,
                    "retry_delay_seconds": t.retry_delay_seconds,
                }
                for t in rows
            ]

    def add_auto_deps(self, run_id: str, roots: list[str]) -> None:
        """Insert a ``dbt deps`` task first and make the root tasks wait for it."""
        with self._sessions.begin() as s:
            s.execute(update(RunTask).where(RunTask.run_id == run_id).values(position=RunTask.position + 1))
            s.add(RunTask(run_id=run_id, position=0, key=AUTO_DEPS_KEY, command=["deps"], depends_on=[]))
            s.execute(
                update(RunTask)
                .where(RunTask.run_id == run_id, RunTask.key.in_(roots))
                .values(depends_on=[AUTO_DEPS_KEY])
            )

    def set_status(self, run_id: str, key: str, status: str) -> None:
        values: dict[str, object] = {"status": status}
        if status == RUNNING:
            values["started_at"] = _now()
        elif status in FINISHED:
            values["finished_at"] = _now()
        with self._sessions.begin() as s:
            s.execute(update(RunTask).where(RunTask.run_id == run_id, RunTask.key == key).values(**values))

    def set_attempt(self, run_id: str, key: str, attempt: int, exit_code: int | None, error: str | None) -> None:
        with self._sessions.begin() as s:
            s.execute(
                update(RunTask)
                .where(RunTask.run_id == run_id, RunTask.key == key)
                .values(attempts=attempt, exit_code=exit_code, error=error)
            )

    def cancel_unfinished(self, run_ids: list[str], error: str) -> None:
        """Tasks of runs that ended without finishing them (crash, restart)."""
        if not run_ids:
            return
        with self._sessions.begin() as s:
            s.execute(
                update(RunTask)
                .where(RunTask.run_id.in_(run_ids), RunTask.status.in_([PENDING, RUNNING]))
                .values(status="cancelled", error=error, finished_at=_now())
            )
