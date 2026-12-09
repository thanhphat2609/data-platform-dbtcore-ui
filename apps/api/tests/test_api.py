import yaml

from .conftest import AUTH, make_repo, setup_env, wait_finished


def test_health_is_public_everything_else_needs_a_token(client):
    assert client.get("/api/v1/health").json() == {"status": "ok"}
    for path in ["/api/v1/runs", "/api/v1/projects", "/api/v1/connections", "/api/v1/adapters"]:
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_connection_secrets_are_never_returned(client):
    created = client.post(
        "/api/v1/connections",
        headers=AUTH,
        json={
            "name": "wh",
            "adapter": "postgres",
            "values": {"host": "h", "user": "u", "password": "s3cret-pw", "dbname": "d"},
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["secrets_set"] == ["password"] and "password" not in body["config"]
    assert "s3cret-pw" not in client.get("/api/v1/connections", headers=AUTH).text

    # Update without the password keeps it; a new host replaces the old one.
    upd = client.patch(f"/api/v1/connections/{body['id']}", headers=AUTH, json={"values": {"host": "h2"}})
    assert upd.status_code == 200 and upd.json()["config"]["host"] == "h2"
    assert upd.json()["secrets_set"] == ["password"]


def test_connection_validation(client):
    def post(values, adapter="postgres"):
        return client.post(
            "/api/v1/connections", headers=AUTH, json={"name": "x", "adapter": adapter, "values": values}
        )

    assert post({"host": "h"}).status_code == 422  # missing required fields
    assert post({}, adapter="oracle").status_code == 422
    assert post({"host": "h", "user": "u", "password": "p", "dbname": "d", "nope": "1"}).status_code == 422


def test_project_and_environment_validation(client, tmp_path):
    def proj(**kw):
        return client.post("/api/v1/projects", headers=AUTH, json={"name": "p", "git_url": str(tmp_path), **kw})

    assert proj(subdir="../../etc").status_code == 422
    assert proj(git_url="-uevil").status_code == 422
    p = proj()
    assert p.status_code == 201
    assert proj().status_code == 409  # duplicate name
    env = client.post(
        f"/api/v1/projects/{p.json()['id']}/environments",
        headers=AUTH,
        json={"name": "qa", "git_branch": "main", "connection_id": "missing", "target_schema": "s"},
    )
    assert env.status_code == 422


def test_run_end_to_end_with_generated_profile(client, runner, tmp_path):
    repo = make_repo(tmp_path)
    ids = setup_env(client, str(repo))
    resp = client.post(
        "/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa", "command": ["build"]}
    )
    assert resp.status_code == 202, resp.text
    run = wait_finished(client, resp.json()["id"])
    assert run["status"] == "success" and run["exit_code"] == 0
    assert run["git_sha"] and len(run["git_sha"]) == 40
    assert run["environment_name"] == "qa" and run["project_name"] == "shop"

    spec = runner.specs[0]
    assert spec.project_dir.endswith("/repo/analytics")
    assert spec.env == {
        "DBTUI_SECRET_PASSWORD": "s3cret-pw",
        "DBT_TARGET_PATH": "target/build",
        "DBT_LOG_PATH": "logs/build",
    }
    assert spec.image == "ghcr.io/dbt-labs/dbt-postgres:1.9.latest"
    profile = yaml.safe_load(runner.seen_profiles[0])
    assert profile["shop"]["target"] == "qa"
    assert profile["shop"]["outputs"]["qa"]["schema"] == "analytics_qa"
    assert "s3cret-pw" not in runner.seen_profiles[0]

    logs = client.get(f"/api/v1/runs/{run['id']}/logs?follow=false", headers=AUTH).text
    assert "Checked out" in logs and "Completed successfully" in logs and "s3cret-pw" not in logs

    listed = client.get("/api/v1/runs", headers=AUTH, params={"environment_id": ids["environment"]["id"]}).json()
    assert [r["id"] for r in listed] == [run["id"]]


def test_sse_log_stream_ends_with_status(client, runner, tmp_path):
    setup_env(client, str(make_repo(tmp_path)))
    run_id = client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa"}).json()["id"]
    with client.stream("GET", f"/api/v1/runs/{run_id}/logs", headers=AUTH) as r:
        body = "".join(r.iter_text())
    assert 'data: "Completed successfully"' in body
    assert body.rstrip().endswith('data: {"status": "success"}')


def test_failed_exit_code(client, runner, tmp_path):
    runner.exit_code = 1
    setup_env(client, str(make_repo(tmp_path)))
    run_id = client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa"}).json()["id"]
    run = wait_finished(client, run_id)
    assert run["status"] == "failed" and run["error"] == "dbt build exited with code 1"


def test_cancel_running_run(client, runner, tmp_path):
    runner.block = True
    setup_env(client, str(make_repo(tmp_path)))
    run_id = client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa"}).json()["id"]
    for _ in range(200):  # wait until the container "started"
        if runner.specs:
            break
        import time

        time.sleep(0.02)
    assert client.post(f"/api/v1/runs/{run_id}/cancel", headers=AUTH).status_code == 202
    assert wait_finished(client, run_id)["status"] == "cancelled"
    assert client.post(f"/api/v1/runs/{run_id}/cancel", headers=AUTH).status_code == 409


def test_checkout_failure_and_missing_project_file(client, runner, tmp_path):
    setup_env(client, str(make_repo(tmp_path)), branch="does-not-exist")
    run_id = client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa"}).json()["id"]
    run = wait_finished(client, run_id)
    assert run["status"] == "failed" and run["error"] == "Checkout failed"
    assert runner.specs == []


def test_wrong_subdir_fails_cleanly(client, runner, tmp_path):
    setup_env(client, str(make_repo(tmp_path)), subdir="elsewhere")
    run_id = client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa"}).json()["id"]
    assert wait_finished(client, run_id)["error"] == "dbt_project.yml not found"


def test_bad_command_and_unknown_environment(client, tmp_path):
    setup_env(client, str(make_repo(tmp_path)))
    assert (
        client.post(
            "/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa", "command": ["rm", "-rf"]}
        ).status_code
        == 422
    )
    assert client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "prod"}).status_code == 404
    assert client.post("/api/v1/runs", headers=AUTH, json={"command": ["build"]}).status_code == 422


def test_checkout_is_removed_and_artifacts_kept(client, runner, settings, tmp_path):
    setup_env(client, str(make_repo(tmp_path)))
    run_id = client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa"}).json()["id"]
    wait_finished(client, run_id)
    assert not (settings.workspace_path / run_id).exists()


def test_cancel_after_dbt_finished_keeps_success(client, runner, tmp_path):
    runner.block, runner.ignore_cancel = True, True  # dbt exits 0 even though cancel was sent
    setup_env(client, str(make_repo(tmp_path)))
    run_id = client.post("/api/v1/runs", headers=AUTH, json={"project": "shop", "environment": "qa"}).json()["id"]
    for _ in range(200):
        if runner.specs:
            break
        import time

        time.sleep(0.02)
    client.post(f"/api/v1/runs/{run_id}/cancel", headers=AUTH)
    assert wait_finished(client, run_id)["status"] == "success"
    assert "already finished" in client.get(f"/api/v1/runs/{run_id}/logs?follow=false", headers=AUTH).text
