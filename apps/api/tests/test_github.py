"""Repository access, GitHub webhooks (pull requests, merges) and check runs."""
import hashlib
import hmac
import json
import os
import stat
import subprocess
from pathlib import Path

import httpx
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi.testclient import TestClient

from app.git.access import GitAccess, check_auth_for_url, git_env, host_of, repo_path_of
from app.github.client import GitHubApp, app_jwt, web_host
from app.main import create_app
from app.runs.checkout import Git

from .conftest import AUTH, TABLES, make_repo, wait_finished

SECRET = "webhook-secret"
GH_URL = "https://github.com/acme/shop.git"


# ---- a fake GitHub ----------------------------------------------------------------------------

class FakeGitHub:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, dict | None, str]] = []
        self.next_check = 100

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
        if "/check-runs/" in path and request.method == "PATCH":
            return httpx.Response(200, json={})
        return httpx.Response(404, json={"message": "Not Found"})

    def checks(self) -> list[tuple[str, dict]]:
        return [(m, b) for m, p, b, _ in self.calls if "check-runs" in p]


@pytest.fixture
def rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def fake_github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def gh_settings(settings, rsa_key):
    pem = rsa_key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption()).decode()
    return settings.model_copy(update={
        "github_app_id": "1234", "github_app_private_key": pem, "github_webhook_secret": SECRET,
        "public_url": "https://dbt.example.com/",
    })


@pytest.fixture
def github_redirect(tmp_path, monkeypatch):
    """Make https://github.com/acme/shop.git resolve to a local repository (git url.insteadOf)."""
    repo = make_repo(tmp_path / "gh")
    gitconfig = tmp_path / "gitconfig"
    gitconfig.write_text(f'[url "file://{repo}"]\n\tinsteadOf = {GH_URL}\n')
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(gitconfig))
    return repo


@pytest.fixture
def gh(gh_settings, runner, fake_github, github_redirect):
    app = create_app(gh_settings, runner,
                     github_app=GitHubApp(gh_settings, transport=httpx.MockTransport(fake_github.handler)))
    with TestClient(app) as c:
        yield c
    if gh_settings.database_url:
        from sqlalchemy import create_engine, text
        engine = create_engine(gh_settings.sqlalchemy_url)
        with engine.begin() as conn:
            for table in TABLES:
                conn.execute(text(f"DELETE FROM {table}"))
        engine.dispose()


def _git(repo: Path, *args: str) -> str:
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", *args], cwd=repo, check=True, env=env, capture_output=True, text=True).stdout.strip()


def _setup(client, git_url=GH_URL, **job):
    conn = client.post("/api/v1/connections", headers=AUTH, json={
        "name": "warehouse", "adapter": "postgres",
        "values": {"host": "db", "user": "dbt", "password": "pw", "dbname": "analytics"}}).json()
    proj = client.post("/api/v1/projects", headers=AUTH, json={"name": "shop", "git_url": git_url,
                                                               "subdir": "analytics"})
    assert proj.status_code == 201, proj.text
    env = client.post(f"/api/v1/projects/{proj.json()['id']}/environments", headers=AUTH, json={
        "name": "prod", "git_branch": "main", "connection_id": conn["id"], "target_schema": "analytics"}).json()
    created = client.post("/api/v1/jobs", headers=AUTH, json={
        "name": "ci", "environment_id": env["id"], "steps": [["build", "--select", "state:modified+"]], **job})
    assert created.status_code == 201, created.text
    return proj.json(), env, created.json()


def _deliver(client, event: str, payload: dict, secret: str = SECRET):
    body = json.dumps(payload).encode()
    sig = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.post("/api/v1/github/webhook", content=body, headers={
        "X-GitHub-Event": event, "X-Hub-Signature-256": sig, "Content-Type": "application/json"})


def _pr(number: int, sha: str, action="opened", base="main", head_repo="acme/shop", draft=False) -> dict:
    return {"action": action, "number": number, "repository": {"full_name": "acme/shop"},
            "pull_request": {"number": number, "draft": draft,
                             "head": {"sha": sha, "ref": "feature", "repo": {"full_name": head_repo}},
                             "base": {"ref": base, "repo": {"full_name": "acme/shop"}}}}


# ---- webhook security -------------------------------------------------------------------------

def test_webhook_needs_a_valid_signature(gh):
    assert _deliver(gh, "ping", {"zen": "hi"}).json()["message"] == "pong"
    assert _deliver(gh, "ping", {}, secret="wrong").status_code == 401
    r = gh.post("/api/v1/github/webhook", content=b"{}", headers={"X-GitHub-Event": "ping"})
    assert r.status_code == 401


def test_webhook_refused_without_a_secret(client):
    r = client.post("/api/v1/github/webhook", content=b"{}", headers={"X-GitHub-Event": "ping"})
    assert r.status_code == 503


# ---- pull requests ----------------------------------------------------------------------------

def test_pull_request_runs_its_commit_in_its_own_schema_and_reports_a_check(gh, runner, fake_github, github_redirect):
    sha = _git(github_redirect, "rev-parse", "HEAD")
    _setup(gh, run_on_pull_request=True)
    r = _deliver(gh, "pull_request", _pr(7, sha))
    assert r.status_code == 200 and len(r.json()["runs"]) == 1, r.text
    run = wait_finished(gh, r.json()["runs"][0])
    assert run["status"] == "success", gh.get(f"/api/v1/runs/{run['id']}/logs?follow=false", headers=AUTH).text
    assert run["trigger"] == "pull_request" and run["pull_request"] == 7 and run["git_sha"] == sha
    assert run["target_schema"] == "analytics_pr_7" and run["github_repo"] == "acme/shop"
    assert "schema: analytics_pr_7" in runner.seen_profiles[-1]
    gh.portal.call(_drain, gh)
    checks = fake_github.checks()
    assert checks[0][0] == "POST" and checks[0][1]["head_sha"] == sha and checks[0][1]["name"] == "dbtui / ci"
    assert checks[0][1]["details_url"] == f"https://dbt.example.com/runs/{run['id']}"
    assert checks[-1][0] == "PATCH" and checks[-1][1]["status"] == "completed"
    assert checks[-1][1]["conclusion"] == "success"
    assert sum(1 for m, _ in checks if m == "POST") == 1  # one check run, then updates
    tokens = [auth for _, p, _, auth in fake_github.calls if "check-runs" in p]
    assert all(t == "Bearer ghs_installtoken" for t in tokens)
    assert gh.get("/api/v1/runs?pull_request=7", headers=AUTH).json()[0]["id"] == run["id"]


async def _drain(client) -> None:
    import asyncio
    manager = client.app.state.manager
    for _ in range(100):
        if not manager._notifying:
            return
        await asyncio.sleep(0.02)


def test_failed_pull_request_run_fails_the_check(gh, runner, fake_github, github_redirect):
    runner.exit_code = 1
    _setup(gh, run_on_pull_request=True)
    r = _deliver(gh, "pull_request", _pr(8, _git(github_redirect, "rev-parse", "HEAD")))
    wait_finished(gh, r.json()["runs"][0])
    gh.portal.call(_drain, gh)
    final = fake_github.checks()[-1][1]
    assert final["conclusion"] == "failure" and "exited with code 1" in final["output"]["title"]


@pytest.mark.parametrize("payload", [
    _pr(9, "a" * 40, head_repo="someone/fork"),  # forks never run with our credentials
    _pr(9, "a" * 40, draft=True),
    _pr(9, "a" * 40, base="develop"),  # no job's environment is on develop
    _pr(9, "a" * 40, action="closed"),
    {**_pr(9, "a" * 40), "repository": {"full_name": "acme/other"},
     "pull_request": {**_pr(9, "a" * 40)["pull_request"],
                      "base": {"ref": "main", "repo": {"full_name": "acme/other"}},
                      "head": {"sha": "a" * 40, "repo": {"full_name": "acme/other"}}}},
])
def test_pull_requests_that_do_not_run(gh, payload):
    _setup(gh, run_on_pull_request=True)
    r = _deliver(gh, "pull_request", payload)
    assert r.status_code == 200 and r.json().get("runs", []) == []


def test_jobs_without_the_trigger_do_not_run(gh, github_redirect):
    _setup(gh)  # run_on_pull_request off
    r = _deliver(gh, "pull_request", _pr(10, _git(github_redirect, "rev-parse", "HEAD")))
    assert r.json()["runs"] == []


def test_new_push_to_a_pull_request_cancels_its_older_run(gh, runner, github_redirect):
    runner.block = True
    sha1 = _git(github_redirect, "rev-parse", "HEAD")
    _setup(gh, run_on_pull_request=True)
    first = _deliver(gh, "pull_request", _pr(11, sha1)).json()["runs"][0]
    import time
    deadline = time.monotonic() + 10
    while gh.get(f"/api/v1/runs/{first}", headers=AUTH).json()["status"] != "running" and time.monotonic() < deadline:
        time.sleep(0.05)
    (github_redirect / "analytics" / "models.sql").write_text("select 1\n")
    _git(github_redirect, "add", ".")
    _git(github_redirect, "commit", "-q", "-m", "change")
    sha2 = _git(github_redirect, "rev-parse", "HEAD")
    second = _deliver(gh, "pull_request", _pr(11, sha2, action="synchronize")).json()["runs"][0]
    assert wait_finished(gh, first)["status"] == "cancelled"
    runner.block = False
    gh.post(f"/api/v1/runs/{second}/cancel", headers=AUTH)  # unblock: the fake runner waits for cancel
    assert wait_finished(gh, second)["git_sha"] == sha2


# ---- merges -----------------------------------------------------------------------------------

def test_push_to_the_environment_branch_runs_merge_jobs(gh, runner, fake_github, github_redirect):
    first = _git(github_redirect, "rev-parse", "HEAD")
    (github_redirect / "analytics" / "more.sql").write_text("select 2\n")
    _git(github_redirect, "add", ".")
    _git(github_redirect, "commit", "-q", "-m", "second")
    _setup(gh, run_on_merge=True)
    push = {"ref": "refs/heads/main", "after": first, "deleted": False, "repository": {"full_name": "acme/shop"}}
    r = _deliver(gh, "push", push)
    run = wait_finished(gh, r.json()["runs"][0])
    # The pushed commit runs, not the newer tip of the branch.
    assert run["status"] == "success" and run["trigger"] == "merge" and run["git_sha"] == first
    assert run["target_schema"] == "analytics" and run["pull_request"] is None
    assert _deliver(gh, "push", {**push, "ref": "refs/heads/feature"}).json()["runs"] == []
    assert _deliver(gh, "push", {**push, "deleted": True}).json()["runs"] == []
    assert _deliver(gh, "push", {**push, "ref": "refs/tags/v1"}).json()["runs"] == []


# ---- repository access ------------------------------------------------------------------------

def test_token_access_is_stored_encrypted_and_never_returned(client):
    r = client.post("/api/v1/projects", headers=AUTH, json={
        "name": "private", "git_url": "https://github.com/acme/private.git",
        "git_auth": "token", "git_token": "ghp_supersecret"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["git_auth"] == "token" and body["git_credentials_set"] and body["github_repo"] == "acme/private"
    assert "ghp_supersecret" not in r.text
    assert "ghp_supersecret" not in client.get("/api/v1/projects", headers=AUTH).text
    # Switching to a deploy key needs an SSH URL; with one, a key pair is generated.
    bad = client.patch(f"/api/v1/projects/{body['id']}", headers=AUTH, json={"git_auth": "deploy_key"})
    assert bad.status_code == 422 and "SSH URL" in bad.json()["detail"]
    ok = client.patch(f"/api/v1/projects/{body['id']}", headers=AUTH, json={
        "git_auth": "deploy_key", "git_url": "git@github.com:acme/private.git"}).json()
    assert ok["git_public_key"].startswith("ssh-ed25519 ") and ok["git_public_key"].endswith(" dbtui-private")
    same = client.patch(f"/api/v1/projects/{body['id']}", headers=AUTH, json={"subdir": "dbt"}).json()
    assert same["git_public_key"] == ok["git_public_key"]
    new = client.patch(f"/api/v1/projects/{body['id']}", headers=AUTH, json={"regenerate_deploy_key": True}).json()
    assert new["git_public_key"] != ok["git_public_key"]
    none = client.patch(f"/api/v1/projects/{body['id']}", headers=AUTH, json={"git_auth": "none"}).json()
    assert none["git_public_key"] is None and not none["git_credentials_set"]


@pytest.mark.parametrize("body,detail", [
    ({"git_auth": "token"}, "Give the token"),
    ({"git_auth": "token", "git_token": "  "}, "must not be empty"),
    ({"git_auth": "deploy_key"}, "SSH URL"),
    ({"git_url": "https://user:pw@github.com/acme/x.git"}, "credentials in the URL"),
])
def test_repository_access_validation(client, body, detail):
    r = client.post("/api/v1/projects", headers=AUTH, json={
        "name": "p", "git_url": "https://github.com/acme/x.git", **body})
    assert r.status_code == 422 and detail in r.json()["detail"], r.text


def test_check_access_lists_branches(client, tmp_path):
    repo = make_repo(tmp_path)
    proj = client.post("/api/v1/projects", headers=AUTH, json={"name": "shop", "git_url": str(repo)}).json()
    conn = client.post("/api/v1/connections", headers=AUTH, json={
        "name": "w", "adapter": "postgres", "values": {"host": "h", "user": "u", "password": "p", "dbname": "d"}}).json()
    client.post(f"/api/v1/projects/{proj['id']}/environments", headers=AUTH, json={
        "name": "dev", "git_branch": "develop", "connection_id": conn["id"], "target_schema": "dev"})
    r = client.post(f"/api/v1/projects/{proj['id']}/check-access", headers=AUTH).json()
    assert r["ok"] and r["default_branch"] == "main" and r["branches"] == ["main"]
    assert r["missing_branches"] == ["develop"]
    gone = client.post("/api/v1/projects", headers=AUTH, json={"name": "gone", "git_url": str(tmp_path / "nope")}).json()
    r = client.post(f"/api/v1/projects/{gone['id']}/check-access", headers=AUTH).json()
    assert not r["ok"] and r["message"]


def test_github_app_project_without_app_fails_clearly(client):
    proj = client.post("/api/v1/projects", headers=AUTH, json={
        "name": "app", "git_url": "https://github.com/acme/app.git", "git_auth": "github_app"}).json()
    r = client.post(f"/api/v1/projects/{proj['id']}/check-access", headers=AUTH).json()
    assert not r["ok"] and "not configured" in r["message"]


def test_github_app_project_clones_with_an_installation_token(gh, fake_github):
    proj, _, _ = _setup(gh)
    gh.patch(f"/api/v1/projects/{proj['id']}", headers=AUTH, json={"git_auth": "github_app"})
    r = gh.post(f"/api/v1/projects/{proj['id']}/check-access", headers=AUTH).json()
    assert r["ok"], r
    paths = [p for _, p, _, _ in fake_github.calls]
    assert "/repos/acme/shop/installation" in paths and "/app/installations/42/access_tokens" in paths


def test_github_status(gh, client):
    st = gh.get("/api/v1/github?check=true", headers=AUTH).json()
    assert st["configured"] and st["app_name"] == "dbtui-test" and st["host"] == "github.com"
    assert st["webhook_url"] == "https://dbt.example.com/api/v1/github/webhook" and st["webhook_secret_set"]
    assert gh.get("/api/v1/github").status_code == 401  # status needs a token; only the webhook does not


def test_github_status_unconfigured(client):
    st = client.get("/api/v1/github?check=true", headers=AUTH).json()
    assert not st["configured"] and st["webhook_url"] is None and st["error"] is None


# ---- units ------------------------------------------------------------------------------------

def test_app_jwt_is_signed_with_the_app_key(rsa_key):
    import base64
    token = app_jwt("1234", rsa_key, now=1_700_000_000)
    header, payload, sig = token.split(".")
    pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
    claims = json.loads(base64.urlsafe_b64decode(pad(payload)))
    assert claims == {"iat": 1_699_999_940, "exp": 1_700_000_540, "iss": "1234"}
    rsa_key.public_key().verify(base64.urlsafe_b64decode(pad(sig)), f"{header}.{payload}".encode(),
                                padding.PKCS1v15(), hashes.SHA256())


def test_url_parsing():
    assert repo_path_of("git@github.com:Acme/Shop.git") == "acme/shop"
    assert repo_path_of("https://github.com/acme/shop") == "acme/shop"
    assert repo_path_of("ssh://git@github.com/acme/shop.git") == "acme/shop"
    assert repo_path_of("https://gitlab.com/group/sub/proj.git") is None
    assert host_of("git@github.com:acme/shop.git") == "github.com"
    assert web_host("https://api.github.com") == "github.com"
    assert web_host("https://ghe.corp.com/api/v3") == "ghe.corp.com"
    with pytest.raises(ValueError):
        check_auth_for_url("token", "git@github.com:acme/shop.git")


def test_git_env_keeps_secrets_out_of_argv(tmp_path):
    env = git_env("https://github.com/acme/shop.git", GitAccess(token="tok"), tmp_path / "s", tmp_path / "kh")
    assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraHeader"
    assert env["GIT_CONFIG_VALUE_0"].startswith("Authorization: Basic ") and "tok" not in env["GIT_CONFIG_VALUE_0"]
    assert repr(GitAccess(token="tok")) == "GitAccess(token)"
    key = "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----"
    env = git_env("git@github.com:acme/shop.git", GitAccess(ssh_private_key=key), tmp_path / "s", tmp_path / "kh")
    key_file = tmp_path / "s" / "id_deploy"
    assert stat.S_IMODE(key_file.stat().st_mode) == 0o600 and "abc" not in env["GIT_SSH_COMMAND"]
    assert "StrictHostKeyChecking=accept-new" in env["GIT_SSH_COMMAND"]


async def test_git_context_deletes_the_key_file(tmp_path):
    key = "-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----"
    async with Git("git@github.com:acme/shop.git", GitAccess(ssh_private_key=key), tmp_path, tmp_path / "kh"):
        assert (tmp_path / ".git-credentials" / "id_deploy").exists()
    assert not (tmp_path / ".git-credentials").exists()
