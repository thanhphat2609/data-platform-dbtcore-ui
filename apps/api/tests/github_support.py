"""Shared helpers for the GitHub tests: a fake GitHub API, signed deliveries, sample events."""

import asyncio
import hashlib
import hmac
import json
import os
import subprocess
from pathlib import Path

import httpx

from .constants import AUTH

SECRET = "webhook-secret"
GH_URL = "https://github.com/acme/shop.git"


# ---- a fake GitHub ----------------------------------------------------------------------------


class FakeGitHub:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None, str]] = []
        self.next_check = 100
        self.pulls: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, request.url.path, body, request.headers.get("Authorization", "")))
        path = request.url.path
        if path == "/app":
            return httpx.Response(200, json={"name": "dbtui-test", "html_url": "https://github.com/apps/dbtui-test"})
        if path.endswith("/installation"):
            return httpx.Response(200, json={"id": 42})
        if path == "/app/installations/42/access_tokens":
            return httpx.Response(201, json={"token": "ghs_installtoken"})
        if path.endswith("/check-runs") and request.method == "POST":
            self.next_check += 1
            return httpx.Response(201, json={"id": self.next_check})
        if path.endswith("/pulls") and request.method == "GET":
            head = request.url.params.get("head", "")
            return httpx.Response(200, json=[p for p in self.pulls if f"acme:{p['head']}" == head])
        if path.endswith("/pulls") and request.method == "POST":
            number = 7 + len(self.pulls)
            self.pulls.append({**body, "html_url": f"https://github.com/acme/shop/pull/{number}"})
            return httpx.Response(201, json={"number": number, "html_url": self.pulls[-1]["html_url"]})
        if "/check-runs/" in path and request.method == "PATCH":
            return httpx.Response(200, json={})
        return httpx.Response(404, json={"message": "Not Found"})

    def checks(self) -> list[tuple[str, dict]]:
        return [(m, b) for m, p, b, _ in self.calls if "check-runs" in p]


def git_in(repo: Path, *args: str) -> str:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    return subprocess.run(["git", *args], cwd=repo, check=True, env=env, capture_output=True, text=True).stdout.strip()


def setup_job(client, git_url=GH_URL, **job):
    conn = client.post(
        "/api/v1/connections",
        headers=AUTH,
        json={
            "name": "warehouse",
            "adapter": "postgres",
            "values": {"host": "db", "user": "dbt", "password": "pw", "dbname": "analytics"},
        },
    ).json()
    proj = client.post(
        "/api/v1/projects", headers=AUTH, json={"name": "shop", "git_url": git_url, "subdir": "analytics"}
    )
    assert proj.status_code == 201, proj.text
    env = client.post(
        f"/api/v1/projects/{proj.json()['id']}/environments",
        headers=AUTH,
        json={"name": "prod", "git_branch": "main", "connection_id": conn["id"], "target_schema": "analytics"},
    ).json()
    created = client.post(
        "/api/v1/jobs",
        headers=AUTH,
        json={"name": "ci", "environment_id": env["id"], "steps": [["build", "--select", "state:modified+"]], **job},
    )
    assert created.status_code == 201, created.text
    return proj.json(), env, created.json()


def deliver(client, event: str, payload: dict, secret: str = SECRET):
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post(
        "/api/v1/github/webhook",
        content=body,
        headers={"X-GitHub-Event": event, "X-Hub-Signature-256": sig, "Content-Type": "application/json"},
    )


def pr_event(number: int, sha: str, action="opened", base="main", head_repo="acme/shop", draft=False) -> dict:
    return {
        "action": action,
        "number": number,
        "repository": {"full_name": "acme/shop"},
        "pull_request": {
            "number": number,
            "draft": draft,
            "head": {"sha": sha, "ref": "feature", "repo": {"full_name": head_repo}},
            "base": {"ref": base, "repo": {"full_name": "acme/shop"}},
        },
    }


async def drain(client) -> None:

    manager = client.app.state.manager
    for _ in range(100):
        if not manager._notifying:
            return
        await asyncio.sleep(0.02)
