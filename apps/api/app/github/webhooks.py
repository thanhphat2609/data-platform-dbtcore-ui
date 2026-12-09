"""Turn GitHub webhook deliveries into runs.

- ``pull_request`` (opened, synchronize, reopened, ready_for_review), not drafts, not forks:
  jobs with ``run_on_pull_request`` whose environment branch is the PR's base branch run the
  PR's head commit into their own schema, ``<target_schema>_pr_<number>``. A newer push to the
  PR cancels that job's older run for the same PR.
- ``push`` to a branch: jobs with ``run_on_merge`` whose environment branch was pushed run that
  commit (skipped when the job is already running, as the scheduler does).

Pull requests from forks never run: their code would run with the environment's warehouse
credentials.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Environment, Job, Project, Run
from ..git.access import host_of, repo_path_of
from ..runner.base import RunStatus
from ..runs.create import job_is_active, new_run

log = logging.getLogger("dbtui.github")

PR_ACTIONS = {"opened", "synchronize", "reopened", "ready_for_review"}
ZERO_SHA = "0" * 40


def verify_signature(secret: str, body: bytes, header: str | None) -> bool:
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header[len("sha256=") :])


@dataclass
class Outcome:
    created: list[str] = field(default_factory=list)  # run ids to submit
    superseded: list[str] = field(default_factory=list)  # active run ids to cancel
    message: str = ""


def _jobs_for(s: Session, host: str, repo: str, branch: str, flag) -> list[tuple[Job, Environment]]:  # noqa: ANN001
    projects = [
        p.id for p in s.scalars(select(Project)) if host_of(p.git_url) == host and repo_path_of(p.git_url) == repo
    ]
    if not projects:
        return []
    return [
        (job, env)
        for job, env in s.execute(
            select(Job, Environment)
            .join(Environment, Job.environment_id == Environment.id)
            .where(Job.project_id.in_(projects), flag.is_(True), Environment.git_branch == branch)
            .order_by(Job.name)
        )
    ]


def handle_pull_request(s: Session, payload: dict, host: str, new_id) -> Outcome:  # noqa: ANN001
    action = payload.get("action")
    pr = payload.get("pull_request") or {}
    if action not in PR_ACTIONS:
        return Outcome(message=f"Ignored pull_request action '{action}'")
    if pr.get("draft"):
        return Outcome(message="Ignored draft pull request")
    base_repo = ((pr.get("base") or {}).get("repo") or {}).get("full_name", "")
    head_repo = ((pr.get("head") or {}).get("repo") or {}).get("full_name", "")
    if not base_repo or head_repo.lower() != base_repo.lower():
        log.info("Skipping pull request %s from a fork (%s)", pr.get("number"), head_repo or "deleted")
        return Outcome(message="Pull requests from forks do not run")
    number, sha, base = int(pr["number"]), pr["head"]["sha"], pr["base"]["ref"]
    repo = base_repo.lower()
    out = Outcome()
    for job, env in _jobs_for(s, host, repo, base, Job.run_on_pull_request):
        out.superseded += s.scalars(
            select(Run.id).where(
                Run.job_id == job.id,
                Run.pull_request == number,
                Run.status.in_([RunStatus.QUEUED, RunStatus.RUNNING]),
            )
        ).all()
        run = new_run(
            s,
            new_id(),
            env,
            job.steps,
            "pull_request",
            job,
            sha=sha,
            pull_request=number,
            target_schema=f"{env.target_schema}_pr_{number}",
            github_repo=repo,
        )
        out.created.append(run.id)
    s.commit()
    out.message = f"{len(out.created)} run(s) for pull request #{number}"
    return out


def handle_push(s: Session, payload: dict, host: str, new_id) -> Outcome:  # noqa: ANN001
    ref, sha = payload.get("ref", ""), payload.get("after", "")
    if not ref.startswith("refs/heads/") or payload.get("deleted") or sha in ("", ZERO_SHA):
        return Outcome(message="Ignored push (not a branch update)")
    branch = ref[len("refs/heads/") :]
    repo = ((payload.get("repository") or {}).get("full_name") or "").lower()
    out = Outcome()
    for job, env in _jobs_for(s, host, repo, branch, Job.run_on_merge):
        if job_is_active(s, job.id):
            log.warning("Skipping merge run of job %s: it is already running", job.name)
            continue
        run = new_run(s, new_id(), env, job.steps, "merge", job, sha=sha, github_repo=repo)
        out.created.append(run.id)
    s.commit()
    out.message = f"{len(out.created)} run(s) for {branch}"
    return out
