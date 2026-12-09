"""Creating runs: one place for the API, jobs, the scheduler, GitHub and job dependencies."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Environment, Job, Run
from ..jobs.dag import steps_of, tasks_from_steps
from ..runner.base import RunStatus
from ..validation import check_dbt_command
from .tasks_store import add_tasks

MAX_STEPS = 10


def check_steps(steps: list[list[str]]) -> list[list[str]]:
    if not steps:
        raise ValueError("Give at least one dbt command")
    if len(steps) > MAX_STEPS:
        raise ValueError(f"At most {MAX_STEPS} steps")
    return [check_dbt_command(list(step)) for step in steps]


def new_run(
    s: Session,
    run_id: str,
    env: Environment,
    tasks: list[dict],
    trigger: str,
    job: Job | None = None,
    *,
    max_parallel: int = 1,
    sha: str | None = None,
    pull_request: int | None = None,
    target_schema: str | None = None,
    github_repo: str | None = None,
    triggered_by_run_id: str | None = None,
    created_by: str | None = None,
) -> Run:
    """Add a queued run and its tasks (validated, see app/jobs/dag.py). The caller commits and submits it.

    GitHub-triggered runs pin the commit (``sha``); pull request runs also get their own schema."""
    steps = steps_of(tasks)
    run = Run(
        id=run_id,
        environment_id=env.id,
        job_id=job.id if job else None,
        command=steps[0],
        steps=steps,
        status=RunStatus.QUEUED,
        trigger=trigger,
        triggered_by_run_id=triggered_by_run_id,
        created_by=created_by,
        max_parallel=max_parallel,
        git_branch=env.git_branch,
        requested_sha=sha,
        pull_request=pull_request,
        target_schema=target_schema,
        github_repo=github_repo,
    )
    s.add(run)
    s.flush()  # the run exists before its tasks reference it
    add_tasks(s, run_id, tasks)
    return run


def new_job_run(s: Session, run_id: str, job: Job, trigger: str, **kwargs: object) -> Run:
    """A run of a saved job: its tasks, its parallelism, its environment."""
    env = s.get(Environment, job.environment_id)
    return new_run(s, run_id, env, job.tasks, trigger, job, max_parallel=job.max_parallel, **kwargs)


def adhoc_tasks(steps: list[list[str]]) -> list[dict]:
    return tasks_from_steps(check_steps(steps))


def job_is_active(s: Session, job_id: str) -> bool:
    active = [RunStatus.QUEUED, RunStatus.RUNNING]
    return s.scalar(select(Run.id).where(Run.job_id == job_id, Run.status.in_(active)).limit(1)) is not None
