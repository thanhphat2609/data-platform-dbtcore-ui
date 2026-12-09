"""Sign-in, sessions, roles and the users admin. Tokens and the audit log: test_access.py."""

from app.users import policy
from app.users.passwords import hash_password, verify_password

from .constants import AUTH
from .users_support import CSRF, PASSWORD, add_user, login, setup_admin


def test_passwords_are_salted_scrypt_hashes():
    h = hash_password(PASSWORD)
    assert h.startswith("scrypt$") and PASSWORD not in h and h != hash_password(PASSWORD)
    assert verify_password(PASSWORD, h) and not verify_password("wrong password!", h)
    assert not verify_password(PASSWORD, "garbage")


def test_first_admin_needs_a_bootstrap_token_and_only_once(client):
    assert client.get("/api/v1/auth/status").json() == {"setup_required": True}
    body = {"email": "Admin@Example.com", "name": "Admin", "password": PASSWORD}
    assert client.post("/api/v1/auth/setup", json=body).status_code == 401
    assert client.post("/api/v1/auth/setup", headers={"Authorization": "Bearer nope"}, json=body).status_code == 401
    short = {**body, "password": "short"}
    assert client.post("/api/v1/auth/setup", headers=AUTH, json=short).status_code == 422
    admin = setup_admin(client, "Admin@Example.com")
    assert client.get("/api/v1/auth/status").json() == {"setup_required": False}
    me = client.get("/api/v1/auth/me", headers=admin).json()
    assert me["user"]["email"] == "admin@example.com" and me["role"] == "admin"
    assert client.post("/api/v1/auth/setup", headers=AUTH, json=body).status_code == 409


def test_login_cookie_and_csrf(client):
    setup_admin(client)
    assert client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "nope"}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"email": "who@example.com", "password": PASSWORD}).status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": " ADMIN@example.com ", "password": PASSWORD})
    assert r.status_code == 200
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    client.cookies.clear()
    session = {"Cookie": f"dbtui_session={r.cookies['dbtui_session']}"}
    assert client.get("/api/v1/projects", headers=session).status_code == 200
    # A cookie alone never changes anything: a cross-site form cannot send the header.
    new = {"name": "airflow"}
    assert client.post("/api/v1/tokens", headers=session, json=new).status_code == 403
    assert client.post("/api/v1/tokens", headers={**session, **CSRF}, json=new).status_code == 201
    assert client.post("/api/v1/auth/logout", headers={**session, **CSRF}).status_code == 204
    assert client.get("/api/v1/projects", headers=session).status_code == 401
    assert client.get("/api/v1/projects").status_code == 401


def test_roles(client, tmp_path):
    from .conftest import make_repo, setup_env

    admin = setup_admin(client)
    viewer = add_user(client, admin, "vi@example.com", "viewer")
    dev = add_user(client, admin, "dev@example.com", "developer")
    env = setup_env(client, str(make_repo(tmp_path)))["environment"]
    job = {"name": "nightly", "environment_id": env["id"], "steps": [["build"]]}
    assert client.get("/api/v1/jobs", headers=viewer).status_code == 200
    assert client.post("/api/v1/jobs", headers=viewer, json=job).status_code == 403
    made = client.post("/api/v1/jobs", headers=dev, json=job)
    assert made.status_code == 201
    run = client.post("/api/v1/runs", headers=dev, json={"job_id": made.json()["id"]}).json()
    assert run["created_by"] == "dev@example.com"
    assert client.post("/api/v1/runs", headers=viewer, json={"job_id": made.json()["id"]}).status_code == 403
    conn = {"name": "w2", "adapter": "postgres", "values": {"host": "h", "user": "u", "password": "p", "dbname": "d"}}
    assert client.post("/api/v1/connections", headers=dev, json=conn).status_code == 403
    assert client.post("/api/v1/connections", headers=admin, json=conn).status_code == 201
    assert client.get("/api/v1/users", headers=dev).status_code == 403
    assert client.get("/api/v1/audit", headers=viewer).status_code == 403
    assert len(client.get("/api/v1/users", headers=admin).json()) == 3


def test_every_route_has_a_rule(client):
    """New write routes are admin-only unless listed in the policy: make sure that is on purpose."""
    paths = client.app.openapi()["paths"]
    writes = {(m.upper(), p) for p, ops in paths.items() for m in ops if m != "get"}
    open_routes = {("POST", "/api/v1/auth/login"), ("POST", "/api/v1/auth/setup"), ("POST", "/api/v1/github/webhook")}
    listed = policy.VIEWER_WRITES | policy.DEVELOPER_WRITES
    assert listed <= writes  # no stale entries
    admin_only = writes - listed - open_routes
    assert {p for _, p in admin_only} >= {"/api/v1/connections", "/api/v1/projects", "/api/v1/users"}


def test_admin_changes_users(client):
    admin = setup_admin(client)
    dev = add_user(client, admin, "dev@example.com", "developer")
    me = client.get("/api/v1/auth/me", headers=admin).json()["user"]
    users = {u["email"]: u for u in client.get("/api/v1/users", headers=admin).json()}
    dup = {"email": "DEV@example.com", "name": "x", "role": "viewer", "password": PASSWORD}
    assert client.post("/api/v1/users", headers=admin, json=dup).status_code == 409
    bad = {**dup, "email": "x@y.z", "role": "owner"}
    assert client.post("/api/v1/users", headers=admin, json=bad).status_code == 422
    # The last active admin cannot be demoted or disabled.
    assert client.patch(f"/api/v1/users/{me['id']}", headers=admin, json={"role": "viewer"}).status_code == 409
    assert client.patch(f"/api/v1/users/{me['id']}", headers=admin, json={"disabled": True}).status_code == 409
    # A role change signs the user out everywhere; disabling stops sign-in.
    dev_id = users["dev@example.com"]["id"]
    assert client.patch(f"/api/v1/users/{dev_id}", headers=admin, json={"role": "viewer"}).json()["role"] == "viewer"
    assert client.get("/api/v1/projects", headers=dev).status_code == 401
    assert client.patch(f"/api/v1/users/{dev_id}", headers=admin, json={"disabled": True}).json()["disabled"]
    r = client.post("/api/v1/auth/login", json={"email": "dev@example.com", "password": PASSWORD})
    assert r.status_code == 401
    client.patch(f"/api/v1/users/{dev_id}", headers=admin, json={"disabled": False, "password": "a new password 1"})
    assert login(client, "dev@example.com", "a new password 1")


def test_change_own_password(client):
    admin = setup_admin(client)
    other = login(client, "admin@example.com")
    body = {"current_password": "wrong", "new_password": "another long one"}
    assert client.post("/api/v1/auth/password", headers=admin, json=body).status_code == 403
    body["current_password"] = PASSWORD
    assert client.post("/api/v1/auth/password", headers=admin, json=body).status_code == 204
    assert client.get("/api/v1/projects", headers=admin).status_code == 200  # this browser stays signed in
    assert client.get("/api/v1/projects", headers=other).status_code == 401  # others are signed out
    assert login(client, "admin@example.com", "another long one")


def test_failed_sign_ins_are_throttled(client):
    setup_admin(client)
    for _ in range(10):
        r = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "wrong"})
        assert r.status_code == 401
    r = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": PASSWORD})
    assert r.status_code == 429
