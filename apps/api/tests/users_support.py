"""Helpers for tests that sign in: each user's requests carry their own session cookie explicitly."""

from fastapi.testclient import TestClient

from .constants import AUTH

PASSWORD = "correct horse battery"
CSRF = {"X-Requested-With": "dbtui"}


def _session(client: TestClient, response) -> dict:  # noqa: ANN001
    assert response.status_code in (200, 201), response.text
    token = response.cookies.get("dbtui_session")
    client.cookies.clear()  # keep the client neutral; callers pass the cookie they mean
    return {"Cookie": f"dbtui_session={token}", **CSRF}


def setup_admin(client: TestClient, email: str = "admin@example.com") -> dict:
    r = client.post("/api/v1/auth/setup", headers=AUTH, json={"email": email, "name": "Admin", "password": PASSWORD})
    return _session(client, r)


def login(client: TestClient, email: str, password: str = PASSWORD) -> dict:
    return _session(client, client.post("/api/v1/auth/login", json={"email": email, "password": password}))


def add_user(client: TestClient, admin: dict, email: str, role: str) -> dict:
    r = client.post(
        "/api/v1/users", headers=admin, json={"email": email, "name": email, "role": role, "password": PASSWORD}
    )
    assert r.status_code == 201, r.text
    return login(client, email)


def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
