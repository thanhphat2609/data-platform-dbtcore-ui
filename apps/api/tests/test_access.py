"""API tokens with a role and a project, and the audit log."""

from .conftest import make_repo, setup_env, wait_finished
from .constants import AUTH
from .users_support import add_user, bearer, setup_admin


def _token(client, headers, **body) -> dict:  # noqa: ANN001
    r = client.post("/api/v1/tokens", headers=headers, json={"name": "ci", **body})
    assert r.status_code == 201, r.text
    return r.json()


def test_tokens_never_exceed_their_owner(client):
    admin = setup_admin(client)
    dev = add_user(client, admin, "dev@example.com", "developer")
    assert client.post("/api/v1/tokens", headers=dev, json={"name": "x", "role": "admin"}).status_code == 403
    made = _token(client, dev)
    assert made["role"] == "developer" and made["owner_email"] == "dev@example.com"
    tok = bearer(made["token"])
    assert client.get("/api/v1/auth/me", headers=tok).json()["name"] == "token ci (dev@example.com)"
    # Users see their own tokens; admins see all.
    _token(client, admin)
    assert len(client.get("/api/v1/tokens", headers=dev).json()) == 1
    assert len(client.get("/api/v1/tokens", headers=admin).json()) == 2
    # Demoting the owner demotes the token; disabling the owner stops it.
    assert client.get("/api/v1/auth/me", headers=tok).json()["user"] is None  # a token is not a signed-in user
    users = {u["email"]: u["id"] for u in client.get("/api/v1/users", headers=admin).json()}
    client.patch(f"/api/v1/users/{users['dev@example.com']}", headers=admin, json={"role": "viewer"})
    assert client.get("/api/v1/auth/me", headers=tok).json()["role"] == "viewer"
    assert client.post("/api/v1/jobs", headers=tok, json={}).status_code == 403
    client.patch(f"/api/v1/users/{users['dev@example.com']}", headers=admin, json={"disabled": True})
    assert client.get("/api/v1/projects", headers=tok).status_code == 401
    # Another user's token cannot be revoked by a non-admin.
    viewer = add_user(client, admin, "vi@example.com", "viewer")
    assert client.delete(f"/api/v1/tokens/{made['id']}", headers=viewer).status_code == 404


def test_project_token_sees_and_runs_only_its_project(client, tmp_path):
    shop = setup_env(client, str(make_repo(tmp_path / "a")))
    other_proj = client.post(
        "/api/v1/projects", headers=AUTH, json={"name": "other", "git_url": str(make_repo(tmp_path / "b"))}
    ).json()
    other_env = client.post(
        f"/api/v1/projects/{other_proj['id']}/environments",
        headers=AUTH,
        json={"name": "qa", "git_branch": "main", "connection_id": shop["connection"]["id"], "target_schema": "o"},
    ).json()
    other_run = client.post("/api/v1/runs", headers=AUTH, json={"environment_id": other_env["id"]}).json()
    wait_finished(client, other_run["id"])

    scoped = bearer(_token(client, AUTH, role="developer", project_id=shop["project"]["id"])["token"])
    assert [p["name"] for p in client.get("/api/v1/projects", headers=scoped).json()] == ["shop"]
    run = client.post("/api/v1/runs", headers=scoped, json={"project": "shop", "environment": "qa"})
    assert run.status_code == 202 and run.json()["created_by"] == "token ci"
    wait_finished(client, run.json()["id"])
    assert [r["id"] for r in client.get("/api/v1/runs", headers=scoped).json()] == [run.json()["id"]]
    for path in (f"/api/v1/runs/{other_run['id']}", f"/api/v1/runs/{other_run['id']}/results"):
        assert client.get(path, headers=scoped).status_code == 404
    assert client.get(f"/api/v1/environments/{other_env['id']}/lineage", headers=scoped).status_code == 404
    other = client.post("/api/v1/runs", headers=scoped, json={"environment_id": other_env["id"]})
    assert other.status_code == 404
    assert client.get("/api/v1/connections", headers=scoped).status_code == 403
    assert client.post("/api/v1/tokens", headers=scoped, json={"name": "more"}).status_code == 403
    assert client.get(f"/api/v1/projects/{other_proj['id']}", headers=scoped).status_code == 404


def test_deleting_a_project_removes_its_tokens(client, tmp_path):
    proj = client.post("/api/v1/projects", headers=AUTH, json={"name": "gone", "git_url": str(make_repo(tmp_path))})
    made = _token(client, AUTH, project_id=proj.json()["id"])
    assert client.delete(f"/api/v1/projects/{proj.json()['id']}", headers=AUTH).status_code == 204
    assert made["id"] not in {t["id"] for t in client.get("/api/v1/tokens", headers=AUTH).json()}
    assert client.get("/api/v1/projects", headers=bearer(made["token"])).status_code == 401


def test_audit_log_records_who_did_what(client, tmp_path):
    admin = setup_admin(client)
    dev = add_user(client, admin, "dev@example.com", "developer")
    client.post("/api/v1/auth/login", json={"email": "dev@example.com", "password": "wrong"})
    client.cookies.clear()
    env = setup_env(client, str(make_repo(tmp_path)))["environment"]
    job = client.post(
        "/api/v1/jobs", headers=dev, json={"name": "nightly", "environment_id": env["id"], "steps": [["build"]]}
    ).json()
    client.patch(f"/api/v1/jobs/{job['id']}", headers=dev, json={"max_parallel": 2})
    run = client.post("/api/v1/runs", headers=dev, json={"job_id": job["id"]}).json()
    wait_finished(client, run["id"])
    assert client.post("/api/v1/connections", headers=dev, json={}).status_code == 403  # refused: not recorded

    events = client.get("/api/v1/audit", headers=admin).json()
    seen = [(e["actor_name"], e["action"], e["target_id"]) for e in reversed(events)]
    users = {u["email"]: u["id"] for u in client.get("/api/v1/users", headers=admin).json()}
    assert seen[0] == ("admin@example.com", "auth.setup", users["admin@example.com"])
    assert ("admin@example.com", "user.create", users["dev@example.com"]) in seen
    assert ("dev@example.com", "auth.login", users["dev@example.com"]) in seen
    assert ("dev@example.com", "auth.login_failed", users["dev@example.com"]) in seen
    assert ("bootstrap token", "connection.create", env["connection_id"]) in seen
    assert ("dev@example.com", "job.create", job["id"]) in seen
    assert ("dev@example.com", "job.update", job["id"]) in seen
    assert ("dev@example.com", "run.create", run["id"]) in seen
    assert not any(a == "connection.create" and n == "dev@example.com" for n, a, _ in seen)
    only = client.get("/api/v1/audit?actor=dev@&action=job.", headers=admin).json()
    assert {e["action"] for e in only} == {"job.create", "job.update"}
