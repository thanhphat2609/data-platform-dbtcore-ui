"""Report finished job runs to the job's channels.

``sync(run_id)`` is a RunManager listener (called when a run is queued, starts and finishes, and for runs a
restart interrupted). For a finished run of a job that asks for its outcome, it claims the run with a
conditional UPDATE on ``notified_at`` (so one process sends, once; ADR 0006), then sends to each channel.
A channel that fails is logged and never affects the run or the other channels.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from ..connections.secrets import SecretBox
from ..db.models import Environment, Job, JobNotification, NotificationChannel, Project, Run, RunTask
from .message import RunSummary
from .send import NotifyError, Sender

log = logging.getLogger("dbtui.notifications")
FINISHED = ("success", "failed", "cancelled")


class Notifier:
    def __init__(self, sessions: sessionmaker[Session], secrets: SecretBox, sender: Sender, public_url: str) -> None:
        self._sessions = sessions
        self._secrets = secrets
        self._sender = sender
        self._public_url = public_url.rstrip("/")

    async def sync(self, run_id: str) -> None:
        try:
            claimed = self._claim(run_id)
            if claimed is None:
                return
            summary, channels = claimed
            for name, kind, url, recipients in channels:
                try:
                    await self._sender.send(kind, url, recipients, summary)
                    log.info("run %s: notified %s", run_id, name)
                except NotifyError as exc:
                    log.warning("run %s: notification to %s failed: %s", run_id, name, exc)
        except Exception:  # notifications must never break the run manager
            log.exception("run %s: notifications failed", run_id)

    def _claim(self, run_id: str) -> tuple[RunSummary, list[tuple[str, str, str, list[str]]]] | None:
        with self._sessions.begin() as s:
            run = s.get(Run, run_id)
            if run is None or run.status not in FINISHED or run.notified_at or not run.job_id:
                return None
            job = s.get(Job, run.job_id)
            if job is None or run.status not in (job.notify_on or []):
                return None
            rows = s.scalars(
                select(NotificationChannel)
                .join(JobNotification, JobNotification.channel_id == NotificationChannel.id)
                .where(JobNotification.job_id == job.id)
                .order_by(NotificationChannel.name)
            ).all()
            if not rows:
                return None
            won = s.execute(
                update(Run).where(Run.id == run_id, Run.notified_at.is_(None)).values(notified_at=datetime.now(UTC))
            ).rowcount
            if not won:
                return None  # another process (or call) is sending it
            channels = [(c.name, c.kind, self._url(c), list(c.recipients or [])) for c in rows]
            return self._summary(s, run, job), channels

    def _url(self, channel: NotificationChannel) -> str:
        return self._secrets.decrypt(channel.url_encrypted).get("url", "") if channel.url_encrypted else ""

    def _summary(self, s: Session, run: Run, job: Job) -> RunSummary:
        env = s.get(Environment, run.environment_id)
        project = s.get(Project, env.project_id) if env else None
        failed = s.scalars(
            select(RunTask.key).where(RunTask.run_id == run.id, RunTask.status == "failed").order_by(RunTask.position)
        ).all()
        return RunSummary(
            run_id=run.id,
            status=run.status,
            job=job.name,
            project=project.name if project else "?",
            environment=env.name if env else "?",
            trigger=run.trigger,
            started_at=run.started_at,
            finished_at=run.finished_at,
            error=run.error,
            failed_tasks=list(failed),
            url=f"{self._public_url}/runs/{run.id}" if self._public_url else None,
        )
