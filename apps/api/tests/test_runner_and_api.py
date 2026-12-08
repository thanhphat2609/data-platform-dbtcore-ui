import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app, get_runner
from app.runner.base import RunSpec
from app.runner.docker import build_docker_command


def test_docker_command_mounts_project_and_hides_secret_values():
    spec = RunSpec(run_id="abc", project_dir="/ws/shop", command=["build", "-s", "tag:daily"], env={"DB_PASSWORD": "s3cret"})
    cmd = build_docker_command(spec, "img:1")
    assert cmd[:3] == ["docker", "run", "--rm"]
    assert "/ws/shop:/workspace" in cmd
    assert "DB_PASSWORD" in cmd and not any("s3cret" in part for part in cmd)
    assert cmd[-4:] == ["img:1", "build", "-s", "tag:daily"]


class FakeRunner:
    def __init__(self):
        self.started = []

    async def start(self, spec):
        self.started.append(spec)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "api_tokens", "good-token")
    fake = FakeRunner()
    app.dependency_overrides[get_runner] = lambda: fake
    yield TestClient(app), fake
    app.dependency_overrides.clear()


def test_health_is_public(client):
    c, _ = client
    assert c.get("/api/v1/health").json() == {"status": "ok"}


def test_trigger_requires_token(client):
    c, fake = client
    assert c.post("/api/v1/runs", json={"project": "shop"}).status_code == 401
    assert c.post("/api/v1/runs", json={"project": "shop"}, headers={"Authorization": "Bearer nope"}).status_code == 401
    assert fake.started == []


def test_trigger_starts_a_run(client):
    c, fake = client
    r = c.post("/api/v1/runs", json={"project": "shop", "command": ["test"]}, headers={"Authorization": "Bearer good-token"})
    assert r.status_code == 202
    assert fake.started[0].command == ["test"]
