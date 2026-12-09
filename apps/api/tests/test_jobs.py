"""Jobs, multi-step runs, the scheduler and API tokens."""

from datetime import datetime, timedelta

from app.jobs.schedule import as_utc

from .conftest import AUTH, make_repo, setup_env, wait_finished


def _job(client, env_id, **kw):
    body = {"name": "nightly", "environment_id": env_id, "steps": [["seed"], ["build"]], **kw}
    return client.post("/api/v1/jobs", headers=AUTH, json=body)


def _ts(value: str) -> datetime:
    return as_utc(datetime.fromisoformat(value))


def tick(client, now: datetime) -> list[str]:
    return client.portal.call(client.app.state.scheduler.tick, now)


# ---- steps ------------------------------------------------------------------------------------


def test_steps_run_in_order_in_one_run(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    r = client.post(
        "/api/v1/runs",
        headers=AUTH,
        json={"environment_id": ids["environment"]["id"], "steps": [["seed"], ["build", "-s", "tag:daily"]]},
    )
    assert r.status_code == 202, r.text
    run = wait_finished(client, r.json()["id"])
    assert run["status"] == "success"
    assert run["steps"] == [["seed"], ["build", "-s", "tag:daily"]] and run["command"] == ["seed"]
    assert [s.command for s in runner.specs] == [["seed"], ["build", "-s", "tag:daily"]]
    assert [(t["key"], t["depends_on"], t["status"]) for t in run["tasks"]] == [
        ("seed", [], "success"),
        ("build", ["seed"], "success"),
    ]
    log = client.get(f"/api/v1/runs/{run['id']}/logs?follow=false", headers=AUTH).text
    assert "[seed] [dbtui] dbt seed" in log and "[build] [dbtui] dbt build -s tag:daily" in log
    only_build = client.get(f"/api/v1/runs/{run['id']}/logs?follow=false&task=build", headers=AUTH).text
    assert only_build and all(line.startswith("[build] ") for line in only_build.splitlines())


def test_failed_step_stops_the_run(client, runner, tmp_path):
    runner.exit_codes = {"seed": 1}
    ids = setup_env(client, str(make_repo(tmp_path)))
    r = client.post(
        "/api/v1/runs", headers=AUTH, json={"environment_id": ids["environment"]["id"], "steps": [["seed"], ["build"]]}
    )
    run = wait_finished(client, r.json()["id"])
    assert run["status"] == "failed" and run["error"] == "dbt seed exited with code 1 (task seed)"
    assert [s.command for s in runner.specs] == [["seed"]]
    assert [t["status"] for t in run["tasks"]] == ["failed", "upstream_failed"]


def test_packages_get_dbt_deps_first(client, runner, tmp_path):
    setup_env(client, str(make_repo(tmp_path, packages=True)))
    r = client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa"})
    wait_finished(client, r.json()["id"])
    assert [s.command for s in runner.specs] == [["deps"], ["build"]]


def test_run_request_must_name_one_target(client, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    env_id = ids["environment"]["id"]
    for body in (
        {"environment_id": env_id, "project": "shop", "environment": "qa"},
        {"job_id": "x", "steps": [["build"]]},
        {"environment_id": env_id, "command": ["build"], "steps": [["build"]]},
        {"environment_id": env_id, "steps": []},
        {"environment_id": env_id, "command": []},
        {"environment_id": env_id, "steps": [["rm", "-rf"]]},
    ):
        assert client.post("/api/v1/runs", headers=AUTH, json=body).status_code == 422, body


# ---- jobs -------------------------------------------------------------------------------------


def test_job_crud_and_schedule(client, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    env_id = ids["environment"]["id"]
    r = _job(client, env_id, schedule_cron="0 6 * * 1-5", schedule_timezone="Asia/Ho_Chi_Minh", schedule_enabled=True)
    assert r.status_code == 201, r.text
    job = r.json()
    assert job["project_name"] == "shop" and job["environment_name"] == "qa" and job["last_run"] is None
    nxt = _ts(job["next_run_at"]).astimezone()
    assert nxt.astimezone(__import__("zoneinfo").ZoneInfo("Asia/Ho_Chi_Minh")).hour == 6

    assert _job(client, env_id).status_code == 409  # same name in the project
    assert _job(client, env_id, name="x", schedule_cron="every day").status_code == 422
    assert _job(client, env_id, name="y", schedule_enabled=True).status_code == 422  # no cron
    assert _job(client, env_id, name="z", schedule_timezone="Mars/Base").status_code == 422

    r = client.patch(f"/api/v1/jobs/{job['id']}", headers=AUTH, json={"schedule_enabled": False})
    assert r.status_code == 200 and r.json()["next_run_at"] is None
    r = client.patch(f"/api/v1/jobs/{job['id']}", headers=AUTH, json={"schedule_cron": ""})
    assert r.json()["schedule_cron"] is None
    assert [j["name"] for j in client.get("/api/v1/jobs", headers=AUTH).json()] == ["nightly"]


def test_run_a_job_by_id_or_name_and_delete_keeps_history(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    job = _job(client, ids["environment"]["id"]).json()
    r1 = client.post("/api/v1/runs", headers=AUTH, json={"job_id": job["id"], "trigger": "ui"}).json()
    wait_finished(client, r1["id"])
    r2 = client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "job": "nightly"}).json()
    run = wait_finished(client, r2["id"])
    assert run["job_name"] == "nightly" and run["steps"] == [["seed"], ["build"]]
    assert client.get(f"/api/v1/jobs/{job['id']}", headers=AUTH).json()["last_run"]["id"] == r2["id"]
    assert len(client.get(f"/api/v1/runs?job_id={job['id']}", headers=AUTH).json()) == 2
    assert client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "job": "nope"}).status_code == 404

    # an environment used by a job cannot be deleted
    assert client.delete(f"/api/v1/environments/{ids['environment']['id']}", headers=AUTH).status_code == 409
    assert client.delete(f"/api/v1/jobs/{job['id']}", headers=AUTH).status_code == 204
    kept = client.get(f"/api/v1/runs/{r1['id']}", headers=AUTH).json()
    assert kept["job_id"] is None and kept["status"] == "success"


# ---- scheduler --------------------------------------------------------------------------------


def test_scheduler_starts_due_jobs_once(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    job = _job(client, ids["environment"]["id"], schedule_cron="*/5 * * * *", schedule_enabled=True).json()
    planned = _ts(job["next_run_at"])

    assert tick(client, planned - timedelta(seconds=1)) == []  # not due yet
    started = tick(client, planned + timedelta(seconds=20))
    assert len(started) == 1
    assert tick(client, planned + timedelta(seconds=20)) == []  # already claimed
    run = wait_finished(client, started[0])
    assert run["trigger"] == "schedule" and run["job_id"] == job["id"] and run["status"] == "success"
    assert _ts(client.get(f"/api/v1/jobs/{job['id']}", headers=AUTH).json()["next_run_at"]) == planned + timedelta(
        minutes=5
    )


def test_scheduler_skips_missed_ticks_and_overlaps(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    job = _job(client, ids["environment"]["id"], schedule_cron="*/5 * * * *", schedule_enabled=True).json()
    planned = _ts(job["next_run_at"])

    # The API was down for an hour: the old tick is skipped, the schedule moves on.
    late = planned + timedelta(hours=1)
    assert tick(client, late) == []
    nxt = _ts(client.get(f"/api/v1/jobs/{job['id']}", headers=AUTH).json()["next_run_at"])
    assert nxt > late

    # A run still going when the next tick comes: that tick is skipped.
    runner.block = True
    first = tick(client, nxt)
    assert len(first) == 1
    following = _ts(client.get(f"/api/v1/jobs/{job['id']}", headers=AUTH).json()["next_run_at"])
    assert tick(client, following) == []
    client.post(f"/api/v1/runs/{first[0]}/cancel", headers=AUTH)
    assert wait_finished(client, first[0])["status"] == "cancelled"


def test_disabled_schedule_never_fires(client, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    _job(client, ids["environment"]["id"], schedule_cron="* * * * *", schedule_enabled=False)
    assert tick(client, datetime.now().astimezone() + timedelta(days=1)) == []


# ---- API tokens -------------------------------------------------------------------------------


def test_api_tokens_create_use_revoke(client):
    r = client.post("/api/v1/tokens", headers=AUTH, json={"name": "airflow"})
    assert r.status_code == 201
    created = r.json()
    token = created["token"]
    assert token.startswith("dbtui_") and created["prefix"] == token[:12]

    listed = client.get("/api/v1/tokens", headers=AUTH).json()
    assert listed[0]["name"] == "airflow" and "token" not in listed[0] and listed[0]["last_used_at"] is None

    mine = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/projects", headers=mine).status_code == 200
    assert client.get("/api/v1/tokens", headers=AUTH).json()[0]["last_used_at"] is not None

    assert client.delete(f"/api/v1/tokens/{created['id']}", headers=AUTH).status_code == 204
    assert client.get("/api/v1/projects", headers=mine).status_code == 401
    assert client.get("/api/v1/tokens", headers=AUTH).json()[0]["revoked_at"] is not None
    assert client.get("/api/v1/projects", headers={"Authorization": "Bearer dbtui_made-up"}).status_code == 401
    assert client.get("/api/v1/projects", headers=AUTH).status_code == 200  # bootstrap token still works


def test_timestamps_always_carry_utc_offset(client, tmp_path):
    # SQLite drops offsets; without one, browsers read the time as local time.
    ids = setup_env(client, str(make_repo(tmp_path)))
    job = _job(client, ids["environment"]["id"], schedule_cron="0 6 * * *", schedule_enabled=True).json()
    run = client.post("/api/v1/runs", headers=AUTH, json={"job_id": job["id"]}).json()
    wait_finished(client, run["id"])
    again = client.get(f"/api/v1/jobs/{job['id']}", headers=AUTH).json()
    stamps = [
        again["created_at"],
        again["next_run_at"],
        again["last_run"]["created_at"],
        client.get(f"/api/v1/runs/{run['id']}", headers=AUTH).json()["finished_at"],
    ]
    for value in stamps:
        assert datetime.fromisoformat(value.replace("Z", "+00:00")).utcoffset() == timedelta(0), value
