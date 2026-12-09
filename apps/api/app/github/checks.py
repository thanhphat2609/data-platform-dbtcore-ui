"""Mirror GitHub-triggered runs to check runs on their commit.

``sync(run_id)`` is called by the RunManager when a run is queued, starts and finishes. It reads
the run's current state and creates or updates the check run to match, so calls are idempotent
and their order does not matter. Failures are logged and never affect the run.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC

from sqlalchemy import update
from sqlalchemy.orm import Session, sessionmaker

from ..db.models import Job, Run
from ..runner.base import RunStatus
from .client import GitHubApp, GitHubError

log = logging.getLogger("dbtui.github")

CONCLUSION = {RunStatus.SUCCESS: "success", RunStatus.FAILED: "failure", RunStatus.CANCELLED: "cancelled"}


def _iso(dt) -> str:  # noqa: ANN001
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


class CheckReporter:
    def __init__(self, github: GitHubApp, sessions: sessionmaker[Session], public_url: str = "") -> None:
        self._github = github
        self._sessions = sessions
        self._public_url = public_url.rstrip("/")
        # One update at a time: a "queued" and a "running" sync must not both create a check run.
        self._lock = asyncio.Lock()

    def _load(self, run_id: str) -> tuple[Run, str] | None:
        with self._sessions() as s:
            run = s.get(Run, run_id)
            if run is None or not run.github_repo or not run.requested_sha:
                return None
            job = s.get(Job, run.job_id) if run.job_id else None
            s.expunge(run)
            return run, job.name if job else "run"

    def body(self, run: Run, job_name: str) -> dict:
        status = RunStatus(run.status)
        body: dict = {"name": f"dbtui / {job_name}", "external_id": run.id}
        if self._public_url:
            body["details_url"] = f"{self._public_url}/runs/{run.id}"
        if status == RunStatus.QUEUED:
            body["status"] = "queued"
        elif status == RunStatus.RUNNING:
            body["status"] = "in_progress"
            if run.started_at:
                body["started_at"] = _iso(run.started_at)
        else:
            body["status"] = "completed"
            body["conclusion"] = CONCLUSION[status]
            if run.finished_at:
                body["completed_at"] = _iso(run.finished_at)
            schema = f" into schema `{run.target_schema}`" if run.target_schema else ""
            steps = " → ".join("dbt " + " ".join(step) for step in (run.steps or [run.command]))
            body["output"] = {
                "title": {"success": "dbt succeeded", "failure": run.error or "dbt failed", "cancelled": "Cancelled"}[
                    CONCLUSION[status]
                ][:200],
                "summary": f"{steps}{schema}.",
            }
        return body

    async def sync(self, run_id: str) -> None:
        async with self._lock:
            try:
                await self._sync(run_id)
            except GitHubError as exc:
                log.warning("Could not update the GitHub check for run %s: %s", run_id, exc)
            except Exception:  # never let reporting break a run
                log.exception("GitHub check update for run %s failed", run_id)

    async def _sync(self, run_id: str) -> None:
        loaded = await asyncio.to_thread(self._load, run_id)
        if loaded is None:
            return
        run, job_name = loaded
        body = self.body(run, job_name)
        if run.github_check_run_id is None:
            body["head_sha"] = run.requested_sha
            check_id = await self._github.create_check_run(run.github_repo, body)
            await asyncio.to_thread(self._save_id, run_id, check_id)
        else:
            await self._github.update_check_run(run.github_repo, run.github_check_run_id, body)

    def _save_id(self, run_id: str, check_id: int) -> None:
        with self._sessions.begin() as s:
            s.execute(update(Run).where(Run.id == run_id).values(github_check_run_id=check_id))
