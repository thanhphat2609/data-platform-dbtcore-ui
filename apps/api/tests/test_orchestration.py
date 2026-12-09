"""Task DAGs in jobs and runs, retries, cancelling, and jobs that run after other jobs."""

import time

from .conftest import AUTH, make_repo, setup_env, wait_finished

DIAMOND = [
    {"key": "seed", "command": ["seed"]},
    {"key": "staging", "command": ["run", "-s", "staging"], "depends_on": ["seed"]},
    {"key": "snapshots", "command": ["snapshot"], "depends_on": ["seed"]},
    {"key": "marts", "command": ["build", "-s", "marts"], "depends_on": ["staging", "snapshots"]},
]


def _job(client, env_id, name="nightly", **kw):
    body = {"name": name, "environment_id": env_id, "tasks": DIAMOND, **kw}
    r = client.post("/api/v1/jobs", headers=AUTH, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _start(client, job_id):
    r = client.post("/api/v1/runs", headers=AUTH, json={"job_id": job_id})
    assert r.status_code == 202, r.text
    return r.json()


def _runs(client, job_id):
    return client.get(f"/api/v1/runs?job_id={job_id}", headers=AUTH).json()


def _wait_for_run(client, job_id, timeout=10):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        runs = _runs(client, job_id)
        if runs:
            return runs[0]
        time.sleep(0.05)
    raise AssertionError("no run started")


def test_job_tasks_run_as_a_dag_in_parallel(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    job = _job(client, ids["environment"]["id"], max_parallel=2)
    assert job["steps"] == [["seed"], ["run", "-s", "staging"], ["snapshot"], ["build", "-s", "marts"]]
    assert job["max_parallel"] == 2 and job["run_after"] == []
    runner.delay = 0.2
    run = wait_finished(client, _start(client, job["id"])["id"])
    assert run["status"] == "success" and run["max_parallel"] == 2
    assert [(t["key"], t["status"], t["attempts"]) for t in run["tasks"]] == [
        ("seed", "success", 1),
        ("staging", "success", 1),
        ("snapshots", "success", 1),
        ("marts", "success", 1),
    ]
    assert runner.peak == 2  # staging and snapshots together
    assert runner.specs[0].command == ["seed"] and runner.specs[-1].command == ["build", "-s", "marts"]
    assert {s.env["DBT_TARGET_PATH"] for s in runner.specs} == {f"target/{t['key']}" for t in DIAMOND}
    assert len({s.run_id for s in runner.specs}) == 4  # one container name per task


def test_failed_branch_skips_its_downstream_and_retries_happen(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    tasks = [dict(t) for t in DIAMOND]
    tasks[1] = {**tasks[1], "retries": 1, "retry_delay_seconds": 0}
    job = _job(client, ids["environment"]["id"], tasks=tasks)
    runner.exit_sequence = {"run": [1, 0], "snapshot": [2]}
    run = wait_finished(client, _start(client, job["id"])["id"])
    by_key = {t["key"]: t for t in run["tasks"]}
    assert by_key["staging"]["status"] == "success" and by_key["staging"]["attempts"] == 2
    assert by_key["snapshots"]["status"] == "failed" and by_key["snapshots"]["exit_code"] == 2
    assert by_key["marts"]["status"] == "upstream_failed"
    assert run["status"] == "failed" and run["error"] == "dbt snapshot exited with code 2 (task snapshots)"
    log = client.get(f"/api/v1/runs/{run['id']}/logs?follow=false", headers=AUTH).text
    assert "[staging] [dbtui] dbt run exited with code 1: retrying in 0s" in log


def test_cancel_stops_every_running_task(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    tasks = [{"key": "a", "command": ["run"]}, {"key": "b", "command": ["test"]}, DIAMOND[3] | {"depends_on": ["a"]}]
    job = _job(client, ids["environment"]["id"], tasks=tasks)
    runner.block = True
    run_id = _start(client, job["id"])["id"]
    deadline = time.monotonic() + 10
    while runner.active < 2 and time.monotonic() < deadline:
        time.sleep(0.05)
    assert client.post(f"/api/v1/runs/{run_id}/cancel", headers=AUTH).status_code == 202
    run = wait_finished(client, run_id)
    assert run["status"] == "cancelled"
    assert [t["status"] for t in run["tasks"]] == ["cancelled", "cancelled", "cancelled"]


def test_job_runs_after_all_its_upstream_jobs(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    env_id = ids["environment"]["id"]
    one_task = [{"key": "build", "command": ["build"]}]
    a = _job(client, env_id, "load-a", tasks=one_task)
    b = _job(client, env_id, "load-b", tasks=one_task)
    c = _job(client, env_id, "report", tasks=one_task, run_after=[a["id"], b["id"]])
    assert sorted(c["run_after"]) == sorted([a["id"], b["id"]])

    wait_finished(client, _start(client, a["id"])["id"])
    time.sleep(0.3)
    assert _runs(client, c["id"]) == []  # still waiting for load-b
    b_run = wait_finished(client, _start(client, b["id"])["id"])
    c_run = wait_finished(client, _wait_for_run(client, c["id"])["id"])
    assert c_run["trigger"] == "dependency" and c_run["triggered_by_run_id"] == b_run["id"]

    # Each start needs fresh upstream successes: one more load-a run alone starts nothing.
    wait_finished(client, _start(client, a["id"])["id"])
    time.sleep(0.3)
    assert len(_runs(client, c["id"])) == 1


def test_failed_upstream_does_not_start_downstream(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    a = _job(client, ids["environment"]["id"], "load")
    c = _job(client, ids["environment"]["id"], "report", run_after=[a["id"]])
    runner.exit_code = 1
    wait_finished(client, _start(client, a["id"])["id"])
    time.sleep(0.3)
    assert _runs(client, c["id"]) == []


def test_job_dependencies_are_checked(client, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    env_id = ids["environment"]["id"]
    a = _job(client, env_id, "a")
    b = _job(client, env_id, "b", run_after=[a["id"]])
    r = client.patch(f"/api/v1/jobs/{a['id']}", headers=AUTH, json={"run_after": [b["id"]]})
    assert r.status_code == 422 and "in a cycle: b → a → b" in r.text
    r = client.patch(f"/api/v1/jobs/{a['id']}", headers=AUTH, json={"run_after": [a["id"]]})
    assert r.status_code == 422 and "itself" in r.text
    r = client.post("/api/v1/jobs", headers=AUTH, json={"name": "x", "environment_id": env_id, "run_after": ["nope"]})
    assert r.status_code == 422  # neither tasks nor steps
    bad = {"name": "x", "environment_id": env_id, "tasks": DIAMOND, "run_after": ["nope"]}
    r = client.post("/api/v1/jobs", headers=AUTH, json=bad)
    assert r.status_code == 422 and "same project" in r.text
    assert client.get("/api/v1/jobs", headers=AUTH).json()[-1]["name"] == "b"  # nothing half-created
    r = client.patch(f"/api/v1/jobs/{a['id']}", headers=AUTH, json={"max_parallel": 9})
    assert r.status_code == 422
    assert client.delete(f"/api/v1/jobs/{a['id']}", headers=AUTH).status_code == 204
    assert client.get(f"/api/v1/jobs/{b['id']}", headers=AUTH).json()["run_after"] == []


def test_runs_of_one_job_wait_for_each_other(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    job = _job(client, ids["environment"]["id"], tasks=[{"key": "build", "command": ["build"]}])
    runner.delay = 0.3
    first, second = _start(client, job["id"]), _start(client, job["id"])
    first, second = wait_finished(client, first["id"]), wait_finished(client, second["id"])
    assert runner.peak == 1 and first["finished_at"] <= second["started_at"]
    log = client.get(f"/api/v1/runs/{second['id']}/logs?follow=false", headers=AUTH).text
    assert "Waiting for the job's previous run to finish" in log


def test_adhoc_run_with_tasks(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    body = {"environment_id": ids["environment"]["id"], "tasks": DIAMOND, "max_parallel": 3}
    r = client.post("/api/v1/runs", headers=AUTH, json=body)
    assert r.status_code == 202, r.text
    assert [t["status"] for t in r.json()["tasks"]] == ["pending"] * 4
    assert wait_finished(client, r.json()["id"])["status"] == "success"
    r = client.post("/api/v1/runs", headers=AUTH, json={**body, "steps": [["build"]]})
    assert r.status_code == 422


def test_cancel_a_run_waiting_for_its_turn(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    job = _job(client, ids["environment"]["id"], tasks=[{"key": "build", "command": ["build"]}])
    runner.block = True
    first, second = _start(client, job["id"]), _start(client, job["id"])
    deadline = time.monotonic() + 10
    while runner.active < 1 and time.monotonic() < deadline:
        time.sleep(0.05)
    assert client.post(f"/api/v1/runs/{second['id']}/cancel", headers=AUTH).status_code == 202
    assert wait_finished(client, second["id"], timeout=5)["status"] == "cancelled"
    assert client.get(f"/api/v1/runs/{first['id']}", headers=AUTH).json()["status"] == "running"
    client.post(f"/api/v1/runs/{first['id']}/cancel", headers=AUTH)
    assert wait_finished(client, first["id"])["status"] == "cancelled"
