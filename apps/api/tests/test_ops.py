"""Running it: readiness for health checks, Prometheus metrics."""

import re

from .conftest import make_repo, setup_env, wait_finished
from .constants import AUTH
from .users_support import add_user, setup_admin


def test_ready_needs_no_token(client):
    r = client.get("/api/v1/ready")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_metrics_report_runs_and_jobs(client, runner, tmp_path):
    assert client.get("/api/v1/metrics").status_code == 401
    ids = setup_env(client, str(make_repo(tmp_path)))
    body = {"name": "nightly", "environment_id": ids["environment"]["id"], "steps": [["build"]]}
    job = client.post("/api/v1/jobs", headers=AUTH, json=body).json()
    wait_finished(client, client.post("/api/v1/runs", headers=AUTH, json={"job_id": job["id"]}).json()["id"])
    runner.exit_code = 1
    wait_finished(client, client.post("/api/v1/runs", headers=AUTH, json={"job_id": job["id"]}).json()["id"])

    viewer = add_user(client, setup_admin(client), "vi@example.com", "viewer")
    r = client.get("/api/v1/metrics", headers=viewer)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/plain")
    lines = r.text.splitlines()
    assert 'dbtui_runs{status="success"} 1' in lines and 'dbtui_runs{status="failed"} 1' in lines
    assert 'dbtui_job_last_run_failed{project="shop",job="nightly"} 1' in lines
    stamp = next(line for line in lines if line.startswith("dbtui_job_last_success_timestamp_seconds{"))
    assert re.fullmatch(r'\S+\{project="shop",job="nightly"\} 1\d{9}(\.\d+)?', stamp)  # full precision
    assert "# TYPE dbtui_job_last_run_duration_seconds gauge" in lines
    assert any(line.startswith("dbtui_info{version=") for line in lines)
