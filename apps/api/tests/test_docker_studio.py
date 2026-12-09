"""Real end to end for the Studio: compile and preview with dbt in Docker against a real Postgres.

Opt-in, like test_docker_e2e.py (same environment variables).
"""

import os
import shutil
import subprocess
import time

from fastapi.testclient import TestClient

from app.main import create_app

from .conftest import AUTH
from .test_docker_e2e import EXAMPLE, IMAGE, PORT, pytestmark  # noqa: F401  (pytestmark: same opt-in)
from .users_support import add_user, setup_admin


def test_compile_and_preview_with_real_dbt(settings, tmp_path):
    repo = tmp_path / "repo"
    shutil.copytree(EXAMPLE, repo / "jaffle-mini")
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t"}
    env["GIT_COMMITTER_EMAIL"] = "t@t"
    for args in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-q", "-m", "init"]):
        subprocess.run(["git", *args], cwd=repo, check=True, env=env)
    st = settings.model_copy(update={"run_network": "host", "dbt_images": f"postgres={IMAGE}"})
    with TestClient(create_app(st)) as c:  # real DockerRunner
        values = {"host": "127.0.0.1", "port": int(PORT), "user": "warehouse", "password": "warehouse-dev"}
        conn = c.post(
            "/api/v1/connections",
            headers=AUTH,
            json={"name": "wh", "adapter": "postgres", "values": {**values, "dbname": "analytics"}},
        ).json()
        proj = c.post(
            "/api/v1/projects", headers=AUTH, json={"name": "jaffle", "git_url": str(repo), "subdir": "jaffle-mini"}
        ).json()
        ci = c.post(
            f"/api/v1/projects/{proj['id']}/environments",
            headers=AUTH,
            json={"name": "ci", "git_branch": "main", "connection_id": conn["id"], "target_schema": "dbtui_e2e"},
        ).json()
        dev = add_user(c, setup_admin(c), "ana@example.com", "developer")
        base = f"/api/v1/studio/{proj['id']}"
        body = {"branch": "feature/studio", "create_from": "main", "environment_id": ci["id"]}
        assert c.put(base, headers=dev, json=body).status_code == 200

        r = c.post(f"{base}/compile", headers=dev, json={"path": "jaffle-mini/models/staging/stg_orders.sql"}).json()
        assert r["ok"], r
        assert '"dbt_ana"."raw_orders"' in r["compiled"]  # the person's own schema

        sql = "select 42 as answer, 'x' as label union all select 7, null"
        r = c.post(f"{base}/preview", headers=dev, json={"sql": sql, "limit": 10}).json()
        assert r["ok"] and r["columns"] == ["answer", "label"] and r["rows"] == [[42, "x"], [7, None]], r

        r = c.post(f"{base}/compile", headers=dev, json={"sql": "select * from {{ ref('nope') }}"}).json()
        assert not r["ok"] and "nope" in r["errors"][0]
        # dbt's output stays out of the commit.
        changes = c.get(base, headers=dev).json()["status"]["changes"]
        assert changes == [], changes

        # The terminal: a real dbt build of the whole project into the person's schema.
        cmd = c.post(f"{base}/commands", headers=dev, json={"command": "dbt build"}).json()
        url = f"{base}/commands/{cmd['id']}"
        for _ in range(600):
            done = c.get(url, headers=dev).json()
            if done["status"] != "running":
                break
            time.sleep(0.5)
        log = c.get(f"{url}/logs", headers=dev).text
        assert done["status"] == "success", log
        assert "dbt_ana" in log and "Completed successfully" in log
        assert c.get(base, headers=dev).json()["status"]["changes"] == []
