"""Prometheus metrics, read from the app database when scraped (so every API process reports the same).

Alert on what matters: failed runs, jobs that have not succeeded for too long, runs piling up, e.g.
``time() - dbtui_job_last_success_timestamp_seconds > 2 * 86400`` or ``dbtui_job_last_run_failed == 1``.
"""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db.models import Job, Project, Run, StudioCommand, User

RUN_STATUSES = ("queued", "running", "success", "failed", "cancelled")


def _labels(**values: str) -> str:
    def esc(v: str) -> str:
        return v.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")

    return "{" + ",".join(f'{k}="{esc(v)}"' for k, v in values.items()) + "}"


def _number(value: float) -> str:
    """Full precision (Unix times need every digit), integers without a decimal point."""
    return str(int(value)) if float(value).is_integer() else repr(float(value))


def _metric(name: str, kind: str, help_text: str, samples: Iterable[tuple[str, float]]) -> list[str]:
    lines = [f"# HELP {name} {help_text}", f"# TYPE {name} {kind}"]
    lines += [f"{name}{labels} {_number(value)}" for labels, value in samples]
    return lines


def _job_rows(s: Session) -> list[tuple[str, str, Run | None, float | None]]:
    """Each job with its project, its latest finished run and the time of its latest success."""
    jobs = s.execute(select(Job.id, Job.name, Project.name).join(Project, Project.id == Job.project_id)).all()
    last_success = {
        job_id: at
        for job_id, at in s.execute(
            select(Run.job_id, func.max(Run.finished_at)).where(Run.status == "success").group_by(Run.job_id)
        )
    }
    rows = []
    for job_id, job, project in jobs:
        last = s.scalars(
            select(Run)
            .where(Run.job_id == job_id, Run.finished_at.is_not(None), Run.pull_request.is_(None))
            .order_by(Run.finished_at.desc())
            .limit(1)
        ).first()
        ok = last_success.get(job_id)
        rows.append((project, job, last, ok.timestamp() if ok else None))
    return rows


def render(s: Session, version: str) -> str:
    counts = {status: n for status, n in s.execute(select(Run.status, func.count()).group_by(Run.status))}
    out = _metric("dbtui_info", "gauge", "Version of the API.", [(_labels(version=version), 1)])
    out += _metric(
        "dbtui_runs",
        "gauge",
        "Runs in the history, by status (queued and running are the current ones).",
        [(_labels(status=st), counts.get(st, 0)) for st in RUN_STATUSES],
    )
    jobs = _job_rows(s)
    out += _metric(
        "dbtui_job_last_run_failed",
        "gauge",
        "1 when the job's latest finished run (pull request runs aside) failed or was cancelled.",
        [(_labels(project=p, job=j), float(r.status != "success")) for p, j, r, _ in jobs if r],
    )
    out += _metric(
        "dbtui_job_last_run_duration_seconds",
        "gauge",
        "How long the job's latest finished run took.",
        [
            (_labels(project=p, job=j), (r.finished_at - r.started_at).total_seconds())
            for p, j, r, _ in jobs
            if r and r.started_at and r.finished_at
        ],
    )
    out += _metric(
        "dbtui_job_last_success_timestamp_seconds",
        "gauge",
        "When the job last succeeded (Unix time).",
        [(_labels(project=p, job=j), ok) for p, j, _, ok in jobs if ok],
    )
    running = s.scalar(select(func.count()).select_from(StudioCommand).where(StudioCommand.status == "running"))
    out += _metric("dbtui_studio_commands_running", "gauge", "Studio terminal commands running.", [("", running or 0)])
    users = s.scalar(select(func.count()).select_from(User).where(User.disabled_at.is_(None)))
    out += _metric("dbtui_users_active", "gauge", "Users who can sign in.", [("", users or 0)])
    return "\n".join(out) + "\n"
