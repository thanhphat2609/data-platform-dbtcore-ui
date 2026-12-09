import asyncio
import os
import subprocess
import time
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.config import Settings
from app.github.client import GitHubApp
from app.main import create_app
from app.runner.base import RunResult, RunSpec

from .constants import AUTH, TOKEN
from .github_support import GH_URL, SECRET, FakeGitHub


class FakeRunner:
    """Stands in for Docker: records specs and plays back output."""

    def __init__(self) -> None:
        self.specs: list[RunSpec] = []
        self.lines = ["Running with dbt=1.9.0", "Completed successfully"]
        self.exit_code = 0
        self.exit_codes: dict[str, int] = {}  # per dbt subcommand, e.g. {"test": 1}
        self.block = False  # if True, the run waits until cancelled
        self.ignore_cancel = False  # if True, a cancelled run still exits with exit_code
        self.exit_sequence: dict[str, list[int]] = {}  # per subcommand, one code per attempt
        self.delay = 0.0  # seconds each container "runs", to see tasks overlap
        self.active = 0
        self.peak = 0  # most containers running at once
        self.seen_profiles: list[str] = []
        # Files a "dbt" container writes to its target folder, e.g. {"manifest.json": "{...}"}
        self.artifacts: dict[str, str] = {}
        self._cancelled: dict[str, asyncio.Event] = {}
        self._current: dict[str, RunSpec] = {}

    async def start(self, spec: RunSpec) -> None:
        self.specs.append(spec)
        self._current[spec.run_id] = spec
        self._cancelled[spec.run_id] = asyncio.Event()
        self.active += 1
        self.peak = max(self.peak, self.active)
        self.seen_profiles.append((Path(spec.profiles_dir) / "profiles.yml").read_text())
        if self.artifacts:
            target = Path(spec.project_dir) / spec.env.get("DBT_TARGET_PATH", "target")
            target.mkdir(parents=True, exist_ok=True)
            for name, text in self.artifacts.items():
                (target / name).write_text(text)

    async def logs(self, run_id: str) -> AsyncIterator[str]:
        for line in self.lines:
            yield line
        if self.delay:
            await asyncio.sleep(self.delay)
        if self.block:
            await self._cancelled[run_id].wait()

    async def wait(self, run_id: str) -> RunResult:
        self.active -= 1
        killed = self._cancelled[run_id].is_set() and not self.ignore_cancel
        sub = self._current[run_id].command[0]
        code = (
            self.exit_sequence[sub].pop(0) if self.exit_sequence.get(sub) else self.exit_codes.get(sub, self.exit_code)
        )
        return RunResult(exit_code=143 if killed else code)

    async def cancel(self, run_id: str) -> None:
        if run_id in self._cancelled:
            self._cancelled[run_id].set()


def make_repo(root: Path, subdir: str = "analytics", profile: str = "shop", packages: bool = False) -> Path:
    """A local git repo with a dbt project in `subdir` on branch main."""
    repo = root / "repo"
    proj = repo / subdir if subdir else repo
    proj.mkdir(parents=True)
    (proj / "dbt_project.yml").write_text(f"name: shop\nversion: '1.0'\nprofile: {profile}\n")
    if packages:
        (proj / "packages.yml").write_text("packages:\n  - package: dbt-labs/dbt_utils\n    version: 1.3.0\n")
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    for args in (["init", "-q", "-b", "main"], ["add", "."], ["commit", "-q", "-m", "init"]):
        subprocess.run(["git", *args], cwd=repo, check=True, env=env)
    return repo


TABLES = (
    "job_notifications",
    "notification_channels",
    "studio_commands",
    "studio_workspaces",
    "audit_events",
    "user_sessions",
    "run_tasks",
    "runs",
    "job_dependencies",
    "jobs",
    "environments",
    "api_tokens",
    "projects",
    "connections",
    "users",
)


def reset_database(settings: Settings) -> None:
    """Shared Postgres: leave it empty for the next test (SQLite files are per test)."""
    if not settings.database_url:
        return
    engine = create_engine(settings.sqlalchemy_url)
    with engine.begin() as conn:
        for table in TABLES:
            conn.execute(text(f"DELETE FROM {table}"))
    engine.dispose()


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        api_tokens=TOKEN,
        data_dir=str(tmp_path / "data"),
        database_url=os.environ.get("DBTUI_TEST_DATABASE_URL", ""),
        allow_local_repos=True,
        secret_key=Fernet.generate_key().decode(),
        scheduler_enabled=False,  # tests drive the scheduler with tick()
        _env_file=None,
    )


@pytest.fixture
def runner() -> FakeRunner:
    return FakeRunner()


@pytest.fixture
def client(settings: Settings, runner: FakeRunner):
    app = create_app(settings, runner)
    with TestClient(app) as c:
        yield c
    reset_database(settings)


def wait_finished(client: TestClient, run_id: str, timeout: float = 15) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = client.get(f"/api/v1/runs/{run_id}", headers=AUTH).json()
        if run["status"] in ("success", "failed", "cancelled"):
            return run
        time.sleep(0.05)
    raise AssertionError(f"run {run_id} did not finish: {run}")


def setup_env(client: TestClient, git_url: str, subdir: str = "analytics", branch: str = "main") -> dict:
    conn = client.post(
        "/api/v1/connections",
        headers=AUTH,
        json={
            "name": "warehouse",
            "adapter": "postgres",
            "values": {"host": "db.internal", "user": "dbt", "password": "s3cret-pw", "dbname": "analytics"},
        },
    )
    assert conn.status_code == 201, conn.text
    proj = client.post("/api/v1/projects", headers=AUTH, json={"name": "shop", "git_url": git_url, "subdir": subdir})
    assert proj.status_code == 201, proj.text
    env = client.post(
        f"/api/v1/projects/{proj.json()['id']}/environments",
        headers=AUTH,
        json={
            "name": "qa",
            "git_branch": branch,
            "connection_id": conn.json()["id"],
            "target_schema": "analytics_qa",
        },
    )
    assert env.status_code == 201, env.text
    return {"connection": conn.json(), "project": proj.json(), "environment": env.json()}


# ---- GitHub (see github_support.py) ----------------------------------------------------------


@pytest.fixture
def rsa_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


@pytest.fixture
def fake_github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
def gh_settings(settings, rsa_key):
    pem = rsa_key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    return settings.model_copy(
        update={
            "github_app_id": "1234",
            "github_app_private_key": pem,
            "github_webhook_secret": SECRET,
            "public_url": "https://dbt.example.com/",
        }
    )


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
    app = create_app(
        gh_settings, runner, github_app=GitHubApp(gh_settings, transport=httpx.MockTransport(fake_github.handler))
    )
    with TestClient(app) as c:
        yield c
    reset_database(gh_settings)
