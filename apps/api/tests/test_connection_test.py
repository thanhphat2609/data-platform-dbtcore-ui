"""Testing a saved connection (dbt debug --connection) and the hint for a dbt image that is not built."""

import yaml

from app.runner.hints import missing_image_hint

from .conftest import AUTH


def make_connection(client, **values) -> str:
    values = {"host": "db", "dbname": "w", "user": "u", "password": "s3cret-pw", **values}
    res = client.post("/api/v1/connections", headers=AUTH, json={"name": "wh", "adapter": "postgres", "values": values})
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_a_working_connection_reports_ok_and_runs_dbt_debug(client, runner):
    cid = make_connection(client)
    runner.lines = ["Connection test: [OK connection ok]", "All checks passed!"]
    res = client.post(f"/api/v1/connections/{cid}/test", headers=AUTH)
    assert res.status_code == 200, res.text
    assert res.json() == {"ok": True, "output": runner.lines, "hint": None}
    (spec,) = runner.specs
    assert spec.command == ["debug", "--connection"]
    assert spec.env["DBTUI_SECRET_PASSWORD"] == "s3cret-pw"  # by name to the container, never in argv
    assert "s3cret-pw" not in " ".join(spec.command)
    profile = yaml.safe_load(runner.seen_profiles[0])
    assert "s3cret-pw" not in runner.seen_profiles[0]
    assert profile["dbtui_connection_test"]["outputs"]["test"]["host"] == "db"


def test_the_first_pull_of_an_image_is_not_reported_as_a_failure(client, runner):
    cid = make_connection(client)
    runner.lines = [
        "Unable to find image 'ghcr.io/dbt-labs/dbt-postgres:1.9.latest' locally",
        "1.9.latest: Pulling from dbt-labs/dbt-postgres",
        "All checks passed!",
    ]
    body = client.post(f"/api/v1/connections/{cid}/test", headers=AUTH).json()
    assert body == {"ok": True, "output": runner.lines, "hint": None}


def test_a_failing_connection_returns_the_output_with_secrets_masked(client, runner):
    cid = make_connection(client)
    runner.exit_code = 1
    runner.lines = ["Connection test: [ERROR]", "FATAL: password authentication failed (s3cret-pw)"]
    res = client.post(f"/api/v1/connections/{cid}/test", headers=AUTH)
    body = res.json()
    assert body["ok"] is False
    assert body["output"] == ["Connection test: [ERROR]", "FATAL: password authentication failed (***)"]


def test_the_scratch_project_is_removed_afterwards(client, settings):
    cid = make_connection(client)
    client.post(f"/api/v1/connections/{cid}/test", headers=AUTH)
    folder = settings.workspace_path / "connection-tests"
    assert not folder.exists() or not any(folder.iterdir())


def test_unknown_connection_and_roles(client):
    assert client.post("/api/v1/connections/nope/test", headers=AUTH).status_code == 404
    assert client.post("/api/v1/connections/nope/test").status_code == 401


def test_a_missing_local_image_says_what_to_do(client, runner):
    cid = client.post(
        "/api/v1/connections",
        headers=AUTH,
        json={"name": "my", "adapter": "mysql", "values": {"server": "h", "username": "u", "password": "p"}},
    ).json()["id"]
    runner.exit_code = 125
    runner.lines = [
        "Unable to find image 'dbtui-dbt-mysql:1.7' locally",
        "docker: Error response from daemon: pull access denied",
    ]
    body = client.post(f"/api/v1/connections/{cid}/test", headers=AUTH).json()
    assert body["ok"] is False and "make dbt-images" in body["hint"]
    assert any("make dbt-images" in line for line in body["output"])  # also in the log, where a run shows it


def test_image_hints():
    line = "docker: Error response from daemon: pull access denied for x"
    assert "make dbt-images" in missing_image_hint(line, "dbtui-dbt-sqlserver:1.12")
    assert "DBTUI_DBT_IMAGES" in missing_image_hint(line, "ghcr.io/dbt-labs/dbt-postgres:1.9.latest")
    assert missing_image_hint("Running with dbt=1.9.0", "dbtui-dbt-mysql:1.7") is None
    # Printed before every first pull, also one that works: not a failure.
    assert missing_image_hint("Unable to find image 'x' locally", "ghcr.io/dbt-labs/dbt-postgres:1.9.latest") is None
