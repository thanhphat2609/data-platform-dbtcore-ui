"""Real end to end: DockerRunner runs `dbt build` on examples/jaffle-mini against a real Postgres.

Opt-in. Needs a Docker daemon and:
  DBTUI_TEST_DBT_IMAGE        e.g. ghcr.io/dbt-labs/dbt-postgres:1.9.latest
  DBTUI_TEST_WAREHOUSE_PORT   a Postgres on 127.0.0.1 (user/password/db: warehouse/warehouse-dev/analytics)
"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

from .conftest import AUTH, wait_finished

IMAGE = os.environ.get("DBTUI_TEST_DBT_IMAGE")
PORT = os.environ.get("DBTUI_TEST_WAREHOUSE_PORT")
EXAMPLE = Path(__file__).resolve().parents[3] / "examples" / "jaffle-mini"

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not (IMAGE and PORT), reason="set DBTUI_TEST_DBT_IMAGE and DBTUI_TEST_WAREHOUSE_PORT"),
]


def test_dbt_build_in_docker(settings, tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(EXAMPLE, repo / "jaffle-mini")
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    for args in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-q", "-m", "init"]):
        subprocess.run(["git", *args], cwd=repo, check=True, env=env)

    st = settings.model_copy(
        update={"run_network": "host", "dbt_images": f"postgres={IMAGE}", "run_timeout_seconds": 600}
    )
    with TestClient(create_app(st)) as c:  # real DockerRunner
        conn = c.post(
            "/api/v1/connections",
            headers=AUTH,
            json={
                "name": "wh",
                "adapter": "postgres",
                "values": {
                    "host": "127.0.0.1",
                    "port": int(PORT),
                    "user": "warehouse",
                    "password": "warehouse-dev",
                    "dbname": "analytics",
                },
            },
        ).json()
        proj = c.post(
            "/api/v1/projects", headers=AUTH, json={"name": "jaffle", "git_url": str(repo), "subdir": "jaffle-mini"}
        ).json()
        c.post(
            f"/api/v1/projects/{proj['id']}/environments",
            headers=AUTH,
            json={"name": "ci", "git_branch": "main", "connection_id": conn["id"], "target_schema": "dbtui_e2e"},
        )
        run_id = c.post(
            "/api/v1/runs", headers=AUTH, json={"project": "jaffle", "environment": "ci", "command": ["build"]}
        ).json()["id"]
        run = wait_finished(c, run_id, timeout=600)
        logs = c.get(f"/api/v1/runs/{run_id}/logs?follow=false", headers=AUTH).text
        assert run["status"] == "success", logs
        assert "PASS=12" in logs and "ERROR=0" in logs
        assert "warehouse-dev" not in logs
        assert (st.artifacts_path / run_id / "run_results.json").is_file()
