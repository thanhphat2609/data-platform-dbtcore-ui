"""Repository access (tokens, deploy keys, GitHub App), GitHub status, and the git/JWT helpers."""

import base64
import json
import stat

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

from app.git.access import GitAccess, check_auth_for_url, git_env, host_of, repo_path_of
from app.github.client import app_jwt, web_host
from app.runs.checkout import Git

from .conftest import AUTH, make_repo
from .github_support import setup_job

# ---- repository access ------------------------------------------------------------------------


def test_token_access_is_stored_encrypted_and_never_returned(client):
    r = client.post(
        "/api/v1/projects",
        headers=AUTH,
        json={
            "name": "private",
            "git_url": "https://github.com/acme/private.git",
            "git_auth": "token",
            "git_token": "ghp_supersecret",
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["git_auth"] == "token" and body["git_credentials_set"] and body["github_repo"] == "acme/private"
    assert "ghp_supersecret" not in r.text
    assert "ghp_supersecret" not in client.get("/api/v1/projects", headers=AUTH).text
    # Switching to a deploy key needs an SSH URL; with one, a key pair is generated.
    bad = client.patch(f"/api/v1/projects/{body['id']}", headers=AUTH, json={"git_auth": "deploy_key"})
    assert bad.status_code == 422 and "SSH URL" in bad.json()["detail"]
    ok = client.patch(
        f"/api/v1/projects/{body['id']}",
        headers=AUTH,
        json={"git_auth": "deploy_key", "git_url": "git@github.com:acme/private.git"},
    ).json()
    assert ok["git_public_key"].startswith("ssh-ed25519 ") and ok["git_public_key"].endswith(" dbtui-private")
    same = client.patch(f"/api/v1/projects/{body['id']}", headers=AUTH, json={"subdir": "dbt"}).json()
    assert same["git_public_key"] == ok["git_public_key"]
    new = client.patch(f"/api/v1/projects/{body['id']}", headers=AUTH, json={"regenerate_deploy_key": True}).json()
    assert new["git_public_key"] != ok["git_public_key"]
    none = client.patch(f"/api/v1/projects/{body['id']}", headers=AUTH, json={"git_auth": "none"}).json()
    assert none["git_public_key"] is None and not none["git_credentials_set"]


@pytest.mark.parametrize(
    "body,detail",
    [
        ({"git_auth": "token"}, "Give the token"),
        ({"git_auth": "token", "git_token": "  "}, "must not be empty"),
        ({"git_auth": "deploy_key"}, "SSH URL"),
        ({"git_url": "https://user:pw@github.com/acme/x.git"}, "credentials in the URL"),
    ],
)
def test_repository_access_validation(client, body, detail):
    r = client.post(
        "/api/v1/projects", headers=AUTH, json={"name": "p", "git_url": "https://github.com/acme/x.git", **body}
    )
    assert r.status_code == 422 and detail in r.json()["detail"], r.text


def test_check_access_lists_branches(client, tmp_path):
    repo = make_repo(tmp_path)
    proj = client.post("/api/v1/projects", headers=AUTH, json={"name": "shop", "git_url": str(repo)}).json()
    conn = client.post(
        "/api/v1/connections",
        headers=AUTH,
        json={"name": "w", "adapter": "postgres", "values": {"host": "h", "user": "u", "password": "p", "dbname": "d"}},
    ).json()
    client.post(
        f"/api/v1/projects/{proj['id']}/environments",
        headers=AUTH,
        json={"name": "dev", "git_branch": "develop", "connection_id": conn["id"], "target_schema": "dev"},
    )
    r = client.post(f"/api/v1/projects/{proj['id']}/check-access", headers=AUTH).json()
    assert r["ok"] and r["default_branch"] == "main" and r["branches"] == ["main"]
    assert r["missing_branches"] == ["develop"]
    gone = client.post(
        "/api/v1/projects", headers=AUTH, json={"name": "gone", "git_url": str(tmp_path / "nope")}
    ).json()
    r = client.post(f"/api/v1/projects/{gone['id']}/check-access", headers=AUTH).json()
    assert not r["ok"] and r["message"]


def test_github_app_project_without_app_fails_clearly(client):
    proj = client.post(
        "/api/v1/projects",
        headers=AUTH,
        json={"name": "app", "git_url": "https://github.com/acme/app.git", "git_auth": "github_app"},
    ).json()
    r = client.post(f"/api/v1/projects/{proj['id']}/check-access", headers=AUTH).json()
    assert not r["ok"] and "not configured" in r["message"]


def test_github_app_project_clones_with_an_installation_token(gh, fake_github):
    proj, _, _ = setup_job(gh)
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

    token = app_jwt("1234", rsa_key, now=1_700_000_000)
    header, payload, sig = token.split(".")
    pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
    claims = json.loads(base64.urlsafe_b64decode(pad(payload)))
    assert claims == {"iat": 1_699_999_940, "exp": 1_700_000_540, "iss": "1234"}
    rsa_key.public_key().verify(
        base64.urlsafe_b64decode(pad(sig)), f"{header}.{payload}".encode(), padding.PKCS1v15(), hashes.SHA256()
    )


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
