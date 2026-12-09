"""Scheduler: starts jobs whose cron schedule is due.

Runs inside the API process, next to the RunManager. Every `poll_seconds` it looks for enabled
jobs whose `next_run_at` has passed, and for each one:

1. claims it by moving `next_run_at` to the following fire time with a conditional UPDATE
   (only if `next_run_at` is still the value it read). If two API processes poll at once, only
   one claim succeeds, so a schedule never fires twice. Portable SQL: no row locks (ADR 0004).
2. skips the tick if it is late by more than `grace` (the API was down): a missed nightly prod
   run is not started hours later by surprise. The next tick runs normally.
3. skips the tick if the job's previous run is still queued or running, so slow jobs do not
   pile up.
4. otherwise creates a run with trigger "schedule" and hands it to the RunManager.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ..db.models import Environment, Job
from ..runs.create import job_is_active, new_run
from ..runs.manager import RunManager
from .schedule import as_utc, next_fire

log = logging.getLogger("dbtui.scheduler")


class Scheduler:
    def __init__(
        self,
        sessions: sessionmaker[Session],
        manager: RunManager,
        poll_seconds: float = 30,
        grace: timedelta = timedelta(minutes=10),
    ) -> None:
        self._sessions = sessions
        self._manager = manager
        self._poll = poll_seconds
        self._grace = grace
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        self._task = asyncio.get_running_loop().create_task(self._loop(), name="scheduler")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _loop(self) -> None:
        while True:
            try:
                await self.tick()
            except Exception:  # a bad tick must not stop scheduling
                log.exception("scheduler tick failed")
            await asyncio.sleep(self._poll)

    async def tick(self, now: datetime | None = None) -> list[str]:
        """Start due jobs. Returns the ids of the runs it started."""
        run_ids = await asyncio.to_thread(self._claim_due, now or datetime.now(UTC))
        for run_id in run_ids:
            self._manager.submit(run_id)
        return run_ids

    def _claim_due(self, now: datetime) -> list[str]:
        started: list[str] = []
        with self._sessions() as s:
            due = s.scalars(
                select(Job).where(Job.schedule_enabled.is_(True), Job.next_run_at.is_not(None), Job.next_run_at <= now)
            ).all()
            for job in due:
                planned = job.next_run_at
                following = next_fire(job.schedule_cron, job.schedule_timezone, now)
                claimed = (
                    s.execute(
                        update(Job).where(Job.id == job.id, Job.next_run_at == planned).values(next_run_at=following)
                    ).rowcount
                    == 1
                )
                s.commit()
                if not claimed:
                    continue  # another process took this tick
                late = now - as_utc(planned)
                if late > self._grace:
                    log.warning("job %s: skipped the %s run, %s late (API was down?)", job.name, planned, late)
                    continue
                if job_is_active(s, job.id):
                    log.info("job %s: previous run still active, skipping this tick", job.name)
                    continue
                env = s.get(Environment, job.environment_id)
                run = new_run(s, uuid4().hex[:12], env, job.steps, "schedule", job)
                s.commit()
                started.append(run.id)
                log.info("job %s: started scheduled run %s", job.name, run.id)
        return started
