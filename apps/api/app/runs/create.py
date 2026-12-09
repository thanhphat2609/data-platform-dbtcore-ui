"""Creating runs: one place for the API, jobs and the scheduler."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Environment, Job, Run
from ..runner.base import RunStatus
from ..validation import check_dbt_command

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
    steps: list[list[str]],
    trigger: str,
    job: Job | None = None,
    *,
    sha: str | None = None,
    pull_request: int | None = None,
    target_schema: str | None = None,
    github_repo: str | None = None,
) -> Run:
    """Add a queued run (validated steps expected). The caller commits and submits it.

    GitHub-triggered runs pin the commit (``sha``); pull request runs also get their own schema."""
    run = Run(
        id=run_id,
        environment_id=env.id,
        job_id=job.id if job else None,
        command=steps[0],
        steps=steps,
        status=RunStatus.QUEUED,
        trigger=trigger,
        git_branch=env.git_branch,
        requested_sha=sha,
        pull_request=pull_request,
        target_schema=target_schema,
        github_repo=github_repo,
    )
    s.add(run)
    return run


def job_is_active(s: Session, job_id: str) -> bool:
    return (
        s.scalar(
            select(Run.id).where(Run.job_id == job_id, Run.status.in_([RunStatus.QUEUED, RunStatus.RUNNING])).limit(1)
        )
        is not None
    )
