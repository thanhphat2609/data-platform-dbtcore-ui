"""Dependencies between jobs: "run this job after those jobs succeed".

A downstream job starts when every job it runs after has succeeded since it last started this
way (``Job.deps_since``). Several API processes may see the same upstream run finish, so the
start is claimed with a conditional UPDATE on ``deps_since`` (as the scheduler does, ADR 0006).
Pull request runs never start downstream jobs: they build into their own schema.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session, sessionmaker

from ..db.models import Job, JobDependency, Run
from ..runner.base import RunStatus
from ..runs.create import new_job_run
from .dag import find_cycle

log = logging.getLogger("dbtui.jobs")
MAX_UPSTREAMS = 10


def upstreams_of(s: Session, job_ids: list[str]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {job_id: [] for job_id in job_ids}
    if job_ids:
        for dep in s.scalars(select(JobDependency).where(JobDependency.job_id.in_(job_ids))):
            out[dep.job_id].append(dep.upstream_job_id)
    return out


def set_upstreams(s: Session, job: Job, upstream_ids: list[str]) -> None:
    """Replace what ``job`` runs after. Raises ValueError for unknown jobs or a cycle."""
    wanted = list(dict.fromkeys(upstream_ids))
    if len(wanted) > MAX_UPSTREAMS:
        raise ValueError(f"A job can run after at most {MAX_UPSTREAMS} jobs")
    if job.id in wanted:
        raise ValueError("A job cannot run after itself")
    if set(wanted) == set(upstreams_of(s, [job.id])[job.id]):
        return  # unchanged: keep waiting for the same upstream runs
    found = {j.id: j for j in s.scalars(select(Job).where(Job.id.in_(wanted)))} if wanted else {}
    for upstream_id in wanted:
        if upstream_id not in found or found[upstream_id].project_id != job.project_id:
            raise ValueError("Jobs to run after must be jobs of the same project")
    edges: dict[str, list[str]] = {}
    for dep in s.scalars(select(JobDependency).where(JobDependency.job_id != job.id)):
        edges.setdefault(dep.job_id, []).append(dep.upstream_job_id)
    edges[job.id] = wanted
    cycle = find_cycle(edges)
    if cycle:
        names = {row.id: row.name for row in s.execute(select(Job.id, Job.name).where(Job.id.in_(cycle)))}
        raise ValueError("Jobs would run after each other in a cycle: " + " → ".join(names[i] for i in cycle))
    s.execute(delete(JobDependency).where(JobDependency.job_id == job.id))
    for upstream_id in wanted:
        s.add(JobDependency(job_id=job.id, upstream_job_id=upstream_id))
    job.deps_since = datetime.now(UTC)  # only upstream runs from now on count


def forget_job(s: Session, job_id: str) -> None:
    s.execute(delete(JobDependency).where((JobDependency.job_id == job_id) | (JobDependency.upstream_job_id == job_id)))


def _succeeded_since(s: Session, job_id: str, since: datetime) -> bool:
    q = select(Run.id).where(
        Run.job_id == job_id,
        Run.status == RunStatus.SUCCESS,
        Run.pull_request.is_(None),
        Run.finished_at > since,
    )
    return s.scalar(q.limit(1)) is not None


def start_downstream(s: Session, run_id: str, new_id: Callable[[], str]) -> list[str]:
    """After ``run_id`` finished: start the jobs whose upstream jobs have now all succeeded."""
    run = s.get(Run, run_id)
    if run is None or run.status != RunStatus.SUCCESS or not run.job_id or run.pull_request:
        return []
    started: list[str] = []
    downstream_ids = s.scalars(select(JobDependency.job_id).where(JobDependency.upstream_job_id == run.job_id))
    for job in s.scalars(select(Job).where(Job.id.in_(list(downstream_ids))).order_by(Job.name)).all():
        since = job.deps_since
        upstream = upstreams_of(s, [job.id])[job.id]
        if not all(_succeeded_since(s, up, since) for up in upstream):
            continue
        claim = update(Job).where(Job.id == job.id, Job.deps_since == since).values(deps_since=datetime.now(UTC))
        if s.execute(claim).rowcount != 1:
            s.rollback()
            continue  # another process started it
        new = new_job_run(s, new_id(), job, "dependency", triggered_by_run_id=run_id)
        s.commit()
        started.append(new.id)
        log.info("job %s: started run %s after run %s", job.name, new.id, run_id)
    return started


class DependencyTrigger:
    """A RunManager listener: starts downstream jobs when a run succeeds."""

    def __init__(self, sessions: sessionmaker[Session], manager, new_id: Callable[[], str]) -> None:  # noqa: ANN001
        self._sessions = sessions
        self._manager = manager
        self._new_id = new_id

    def _start(self, run_id: str) -> list[str]:
        with self._sessions() as s:
            return start_downstream(s, run_id, self._new_id)

    async def __call__(self, run_id: str) -> None:
        try:
            for new_run_id in await asyncio.to_thread(self._start, run_id):
                self._manager.submit(new_run_id)
        except Exception:  # a failure here must not affect the finished run
            log.exception("starting jobs after run %s failed", run_id)
