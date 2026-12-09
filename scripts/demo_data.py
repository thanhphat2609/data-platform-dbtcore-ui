"""Load the non-prod demo: the sample warehouse, the sample dbt project, environments, jobs, people and a run.

Run it against a running API (make api) in Codespaces or locally, after `make up`:

    make demo

It talks to the API only (no database access), with the bootstrap token, and skips what already exists, so it
can run again. Settings, from the environment:

    DBTUI_URL            the API (default http://127.0.0.1:8000)
    DBTUI_TOKEN          a bootstrap token from DBTUI_API_TOKENS (default dev-token, as in .devcontainer)
    DEMO_PASSWORD        password of the demo people (default: a new random one, printed at the end)
    DEMO_WAREHOUSE_PORT  the sample warehouse's port (default 5433, as in infrastructure/non-prod)
    DEMO_REPO            git URL of the repository holding examples/jaffle-mini (default: this checkout)
    DEMO_WEBHOOK_URL     where the data-alerts channel posts (default: a local port nobody listens on, so
                         its Test shows the error a broken channel gives)

Development only: the demo people's password is printed, and the warehouse password is the sample one.
"""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = os.environ.get("DBTUI_URL", "http://127.0.0.1:8000").rstrip("/") + "/api/v1"
TOKEN = os.environ.get("DBTUI_TOKEN", "dev-token")
ROOT = Path(__file__).resolve().parent.parent
WEBHOOK = "http://127.0.0.1:9/dbt-alerts"
PEOPLE = [
    ("admin@example.com", "Ana Admin", "admin"),
    ("developer@example.com", "Duc Developer", "developer"),
    ("viewer@example.com", "Vi Viewer", "viewer"),
]


class ApiError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"HTTP {status}: {detail}")
        self.status = status


def call(method: str, path: str, body: dict | None = None) -> object:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    request = urllib.request.Request(URL + path, method=method, headers=headers, data=data)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raise ApiError(exc.code, exc.read().decode(errors="replace")[:300]) from None
    return json.loads(raw) if raw else None


def by_name(items: object, name: str) -> dict | None:
    return next((i for i in items if i["name"] == name), None)  # type: ignore[union-attr]


def ensure(kind: str, existing: dict | None, create: callable) -> dict:  # type: ignore[valid-type]
    if existing:
        print(f"  {kind} {existing['name']}: already there")
        return existing
    made = create()
    print(f"  {kind} {made['name']}: created")
    return made


def people(password: str) -> None:
    status = call("GET", "/auth/status")
    if status.get("setup_required"):  # type: ignore[union-attr]
        email, name, _ = PEOPLE[0]
        call("POST", "/auth/setup", {"email": email, "name": name, "password": password})
        print(f"  first admin {email}: created")
    users = call("GET", "/users")
    for email, name, role in PEOPLE[1:]:
        if any(u["email"] == email for u in users):  # type: ignore[union-attr]
            print(f"  {role} {email}: already there")
            continue
        call("POST", "/users", {"email": email, "name": name, "role": role, "password": password})
        print(f"  {role} {email}: created")


def repo_url() -> str:
    if os.environ.get("DEMO_REPO"):
        return os.environ["DEMO_REPO"]
    # The checkout itself (local paths are allowed in dev): its committed main branch is what runs use.
    return str(ROOT)


def main() -> int:
    password = os.environ.get("DEMO_PASSWORD") or secrets.token_urlsafe(12)
    try:
        call("GET", "/auth/status")
    except (OSError, ApiError) as exc:
        print(f"The API does not answer at {URL} ({exc}). Start it with: make api", file=sys.stderr)
        return 1
    print("People")
    people(password)

    print("Warehouse, project, environments")
    port = int(os.environ.get("DEMO_WAREHOUSE_PORT", "5433"))
    values = {
        "host": "127.0.0.1",
        "port": port,
        "user": "warehouse",
        "password": "warehouse-dev",
        "dbname": "analytics",
    }
    conn = ensure(
        "connection",
        by_name(call("GET", "/connections"), "warehouse-dev"),
        lambda: call("POST", "/connections", {"name": "warehouse-dev", "adapter": "postgres", "values": values}),
    )
    body = {"name": "jaffle-mini", "git_url": repo_url(), "subdir": "examples/jaffle-mini"}
    project = ensure(
        "project", by_name(call("GET", "/projects"), "jaffle-mini"), lambda: call("POST", "/projects", body)
    )
    envs = {e["name"]: e for e in call("GET", f"/projects/{project['id']}")["environments"]}  # type: ignore[index]
    for name, schema in (("qa", "jaffle_qa"), ("prod", "jaffle_prod")):
        env = {"name": name, "git_branch": branch(), "connection_id": conn["id"], "target_schema": schema}
        envs[name] = ensure(
            "environment", envs.get(name), lambda e=env: call("POST", f"/projects/{project['id']}/environments", e)
        )

    print("Notification channel")
    hook = {"name": "data-alerts", "kind": "webhook", "url": os.environ.get("DEMO_WEBHOOK_URL", WEBHOOK)}
    alerts = ensure(
        "channel",
        by_name(call("GET", "/notification-channels"), "data-alerts"),
        lambda: call("POST", "/notification-channels", hook),
    )

    print("Jobs")
    prod = envs["prod"]["id"]
    jobs = call("GET", f"/jobs?project_id={project['id']}")
    load = ensure("job", by_name(jobs, "load-seeds"), lambda: call("POST", "/jobs", load_job(prod, alerts)))
    ensure("job", by_name(jobs, "transform"), lambda: call("POST", "/jobs", transform_job(prod, load, alerts)))
    ensure("job", by_name(jobs, "qa-build"), lambda: call("POST", "/jobs", qa_job(envs["qa"]["id"])))

    if not call("GET", f"/runs?job_id={load['id']}"):
        print("A run of load-seeds (transform starts after it)")
        run = call("POST", "/runs", {"job_id": load["id"]})
        wait(run["id"])  # type: ignore[index]

    print()
    print("Open the UI (make web, port 5173) and sign in as:")
    for email, _, role in PEOPLE:
        print(f"  {role:<9} {email}")
    if not os.environ.get("DEMO_PASSWORD"):
        print(f"  password  {password}   (new people only; people that already existed keep theirs)")
    return 0


def branch() -> str:
    out = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True)
    return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() != "HEAD" else "main"


def load_job(env_id: str, channel: dict) -> dict:
    task = {"key": "seeds", "command": ["seed"]}
    return {"name": "load-seeds", "environment_id": env_id, "tasks": [task], "schedule_cron": "0 6 * * *",
            "schedule_timezone": "UTC", "schedule_enabled": True,
            "notify_on": ["failed"], "notify_channel_ids": [channel["id"]]}  # fmt: skip


def transform_job(env_id: str, upstream: dict, channel: dict) -> dict:
    tasks = [
        {"key": "staging", "command": ["run", "-s", "staging"]},
        {"key": "staging-tests", "command": ["test", "-s", "staging"], "depends_on": ["staging"]},
        {"key": "marts", "command": ["run", "-s", "marts"], "depends_on": ["staging"], "retries": 1},
        {"key": "marts-tests", "command": ["test", "-s", "marts"], "depends_on": ["marts"]},
        {"key": "docs", "command": ["docs", "generate"], "depends_on": ["staging-tests", "marts-tests"]},
    ]
    return {"name": "transform", "environment_id": env_id, "tasks": tasks, "max_parallel": 2,
            "run_after": [upstream["id"]], "notify_on": ["failed"], "notify_channel_ids": [channel["id"]]}  # fmt: skip


def qa_job(env_id: str) -> dict:
    return {"name": "qa-build", "environment_id": env_id, "tasks": [{"key": "build", "command": ["build"]}]}


def wait(run_id: str, timeout: float = 600) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        run = call("GET", f"/runs/{run_id}")
        if run["status"] not in ("queued", "running"):  # type: ignore[index]
            print(f"  run {run_id}: {run['status']}")  # type: ignore[index]
            return
        time.sleep(2)
    print(f"  run {run_id}: still running; follow it in the UI")


if __name__ == "__main__":
    sys.exit(main())
