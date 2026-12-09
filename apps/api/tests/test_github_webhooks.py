"""GitHub webhooks: signatures, pull request runs (own schema, checks), merges."""

import time

import pytest

from .conftest import AUTH, wait_finished
from .github_support import deliver, drain, git_in, pr_event, setup_job

# ---- webhook security -------------------------------------------------------------------------


def test_webhook_needs_a_valid_signature(gh):
    assert deliver(gh, "ping", {"zen": "hi"}).json()["message"] == "pong"
    assert deliver(gh, "ping", {}, secret="wrong").status_code == 401
    r = gh.post("/api/v1/github/webhook", content=b"{}", headers={"X-GitHub-Event": "ping"})
    assert r.status_code == 401


def test_webhook_refused_without_a_secret(client):
    r = client.post("/api/v1/github/webhook", content=b"{}", headers={"X-GitHub-Event": "ping"})
    assert r.status_code == 503


# ---- pull requests ----------------------------------------------------------------------------


def test_pull_request_runs_its_commit_in_its_own_schema_and_reports_a_check(gh, runner, fake_github, github_redirect):
    sha = git_in(github_redirect, "rev-parse", "HEAD")
    setup_job(gh, run_on_pull_request=True)
    r = deliver(gh, "pull_request", pr_event(7, sha))
    assert r.status_code == 200 and len(r.json()["runs"]) == 1, r.text
    run = wait_finished(gh, r.json()["runs"][0])
    assert run["status"] == "success", gh.get(f"/api/v1/runs/{run['id']}/logs?follow=false", headers=AUTH).text
    assert run["trigger"] == "pull_request" and run["pull_request"] == 7 and run["git_sha"] == sha
    assert run["target_schema"] == "analytics_pr_7" and run["github_repo"] == "acme/shop"
    assert "schema: analytics_pr_7" in runner.seen_profiles[-1]
    gh.portal.call(drain, gh)
    checks = fake_github.checks()
    assert checks[0][0] == "POST" and checks[0][1]["head_sha"] == sha and checks[0][1]["name"] == "dbtui / ci"
    assert checks[0][1]["details_url"] == f"https://dbt.example.com/runs/{run['id']}"
    assert checks[-1][0] == "PATCH" and checks[-1][1]["status"] == "completed"
    assert checks[-1][1]["conclusion"] == "success"
    assert sum(1 for m, _ in checks if m == "POST") == 1  # one check run, then updates
    tokens = [auth for _, p, _, auth in fake_github.calls if "check-runs" in p]
    assert all(t == "Bearer ghs_installtoken" for t in tokens)
    assert gh.get("/api/v1/runs?pull_request=7", headers=AUTH).json()[0]["id"] == run["id"]


def test_failed_pull_request_run_fails_the_check(gh, runner, fake_github, github_redirect):
    runner.exit_code = 1
    setup_job(gh, run_on_pull_request=True)
    r = deliver(gh, "pull_request", pr_event(8, git_in(github_redirect, "rev-parse", "HEAD")))
    wait_finished(gh, r.json()["runs"][0])
    gh.portal.call(drain, gh)
    final = fake_github.checks()[-1][1]
    assert final["conclusion"] == "failure" and "exited with code 1" in final["output"]["title"]


@pytest.mark.parametrize(
    "payload",
    [
        pr_event(9, "a" * 40, head_repo="someone/fork"),  # forks never run with our credentials
        pr_event(9, "a" * 40, draft=True),
        pr_event(9, "a" * 40, base="develop"),  # no job's environment is on develop
        pr_event(9, "a" * 40, action="closed"),
        {
            **pr_event(9, "a" * 40),
            "repository": {"full_name": "acme/other"},
            "pull_request": {
                **pr_event(9, "a" * 40)["pull_request"],
                "base": {"ref": "main", "repo": {"full_name": "acme/other"}},
                "head": {"sha": "a" * 40, "repo": {"full_name": "acme/other"}},
            },
        },
    ],
)
def test_pull_requests_that_do_not_run(gh, payload):
    setup_job(gh, run_on_pull_request=True)
    r = deliver(gh, "pull_request", payload)
    assert r.status_code == 200 and r.json().get("runs", []) == []


def test_jobs_without_the_trigger_do_not_run(gh, github_redirect):
    setup_job(gh)  # run_on_pull_request off
    r = deliver(gh, "pull_request", pr_event(10, git_in(github_redirect, "rev-parse", "HEAD")))
    assert r.json()["runs"] == []


def test_new_push_to_a_pull_request_cancels_its_older_run(gh, runner, github_redirect):
    runner.block = True
    sha1 = git_in(github_redirect, "rev-parse", "HEAD")
    setup_job(gh, run_on_pull_request=True)
    first = deliver(gh, "pull_request", pr_event(11, sha1)).json()["runs"][0]

    deadline = time.monotonic() + 10
    while gh.get(f"/api/v1/runs/{first}", headers=AUTH).json()["status"] != "running" and time.monotonic() < deadline:
        time.sleep(0.05)
    (github_redirect / "analytics" / "models.sql").write_text("select 1\n")
    git_in(github_redirect, "add", ".")
    git_in(github_redirect, "commit", "-q", "-m", "change")
    sha2 = git_in(github_redirect, "rev-parse", "HEAD")
    second = deliver(gh, "pull_request", pr_event(11, sha2, action="synchronize")).json()["runs"][0]
    assert wait_finished(gh, first)["status"] == "cancelled"
    runner.block = False
    gh.post(f"/api/v1/runs/{second}/cancel", headers=AUTH)  # unblock: the fake runner waits for cancel
    assert wait_finished(gh, second)["git_sha"] == sha2


# ---- merges -----------------------------------------------------------------------------------


def test_push_to_the_environment_branch_runs_merge_jobs(gh, runner, fake_github, github_redirect):
    first = git_in(github_redirect, "rev-parse", "HEAD")
    (github_redirect / "analytics" / "more.sql").write_text("select 2\n")
    git_in(github_redirect, "add", ".")
    git_in(github_redirect, "commit", "-q", "-m", "second")
    setup_job(gh, run_on_merge=True)
    push = {"ref": "refs/heads/main", "after": first, "deleted": False, "repository": {"full_name": "acme/shop"}}
    r = deliver(gh, "push", push)
    run = wait_finished(gh, r.json()["runs"][0])
    # The pushed commit runs, not the newer tip of the branch.
    assert run["status"] == "success" and run["trigger"] == "merge" and run["git_sha"] == first
    assert run["target_schema"] == "analytics" and run["pull_request"] is None
    assert deliver(gh, "push", {**push, "ref": "refs/heads/feature"}).json()["runs"] == []
    assert deliver(gh, "push", {**push, "deleted": True}).json()["runs"] == []
    assert deliver(gh, "push", {**push, "ref": "refs/tags/v1"}).json()["runs"] == []


def test_pull_request_runs_do_not_start_downstream_jobs(gh, runner, github_redirect):
    sha = git_in(github_redirect, "rev-parse", "HEAD")
    _, env, job = setup_job(gh, run_on_pull_request=True)
    body = {"name": "report", "environment_id": env["id"], "steps": [["build"]], "run_after": [job["id"]]}
    report = gh.post("/api/v1/jobs", headers=AUTH, json=body).json()
    run_id = deliver(gh, "pull_request", pr_event(8, sha)).json()["runs"][0]
    assert wait_finished(gh, run_id)["status"] == "success"
    gh.portal.call(drain, gh)
    time.sleep(0.2)
    assert gh.get(f"/api/v1/runs?job_id={report['id']}", headers=AUTH).json() == []
