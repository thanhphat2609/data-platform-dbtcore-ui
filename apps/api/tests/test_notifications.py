"""Notifications: channels (URLs kept secret), which runs a job reports, delivery to Slack, webhooks and email."""

import json
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.notifications import message
from app.notifications.message import RunSummary

from .conftest import make_repo, reset_database, setup_env, wait_finished
from .constants import AUTH
from .users_support import add_user, setup_admin

SLACK = "https://hooks.slack.com/services/T000/B000/sekret-token"


class Hooks:
    """Stands in for Slack and webhook receivers."""

    def __init__(self) -> None:
        self.posts: list[tuple[str, dict]] = []
        self.status = 200

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.posts.append((str(request.url), json.loads(request.content)))
        return httpx.Response(self.status, text="ok")


@pytest.fixture
def hooks():
    return Hooks()


@pytest.fixture
def nclient(settings, runner, hooks):
    app = create_app(settings, runner, notify_transport=httpx.MockTransport(hooks.handler))
    with TestClient(app) as c:
        yield c
    reset_database(settings)


def test_message_formats():
    start = datetime(2026, 1, 1, tzinfo=UTC)
    s = RunSummary(
        run_id="r1", status="failed", job="nightly", project="shop", environment="prod", trigger="schedule",
        started_at=start, finished_at=start + timedelta(seconds=192), error="Task build failed",
        failed_tasks=["build"], url="https://dbt.example.com/runs/r1",
    )  # fmt: skip
    text = message.text(s)
    assert (
        text.startswith("❌ Job nightly failed in shop / prod") and "3m 12s" in text and "Failed tasks: build" in text
    )
    assert "<https://dbt.example.com/runs/r1|Open the run>" in message.slack(s)["text"]
    payload = message.webhook(s)
    assert payload["event"] == "run.finished" and payload["run"]["failed_tasks"] == ["build"]


def _channel(client, **body):
    r = client.post("/api/v1/notification-channels", headers=AUTH, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_channels_keep_urls_secret_and_are_admin_only(nclient):
    out = _channel(nclient, name="data-team", kind="slack", url=SLACK)
    assert out["url_host"] == "hooks.slack.com" and "sekret" not in json.dumps(out)
    listed = nclient.get("/api/v1/notification-channels", headers=AUTH).text
    assert "sekret" not in listed
    for bad, why in [
        ({"name": "x", "kind": "sms", "url": SLACK}, "Kind"),
        ({"name": "x", "kind": "webhook", "url": "ftp://x"}, "https://"),
        ({"name": "x", "kind": "email", "recipients": ["not-an-email"]}, "Not an email"),
    ]:
        r = nclient.post("/api/v1/notification-channels", headers=AUTH, json=bad)
        assert r.status_code == 422 and why in r.text
    assert nclient.post("/api/v1/notification-channels", headers=AUTH, json={**out, "url": SLACK}).status_code == 409

    dev = add_user(nclient, setup_admin(nclient), "dev@example.com", "developer")
    assert nclient.get("/api/v1/notification-channels", headers=dev).status_code == 200
    r = nclient.post("/api/v1/notification-channels", headers=dev, json={"name": "y", "kind": "slack", "url": SLACK})
    assert r.status_code == 403
    renamed = nclient.patch(f"/api/v1/notification-channels/{out['id']}", headers=AUTH, json={"name": "team"})
    assert renamed.json()["name"] == "team" and renamed.json()["url_host"] == "hooks.slack.com"


def _job(client, ids, notify_on, channels):
    body = {
        "name": "nightly",
        "environment_id": ids["environment"]["id"],
        "steps": [["build"]],
        "notify_on": notify_on,
        "notify_channel_ids": channels,
    }
    r = client.post("/api/v1/jobs", headers=AUTH, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _run(client, job_id):
    return wait_finished(client, client.post("/api/v1/runs", headers=AUTH, json={"job_id": job_id}).json()["id"])


def _wait_posts(hooks, n, timeout=5.0):
    deadline = time.monotonic() + timeout
    while len(hooks.posts) < n and time.monotonic() < deadline:
        time.sleep(0.05)
    return hooks.posts


def test_failed_runs_are_reported_once_to_the_jobs_channels(nclient, runner, hooks, tmp_path):
    ids = setup_env(nclient, str(make_repo(tmp_path)))
    slack = _channel(nclient, name="slack", kind="slack", url=SLACK)
    hook = _channel(nclient, name="hook", kind="webhook", url="https://ops.example.com/dbt")
    job = _job(nclient, ids, ["failed"], [slack["id"], hook["id"]])
    assert job["notify_on"] == ["failed"] and sorted(job["notify_channel_ids"]) == sorted([slack["id"], hook["id"]])

    assert _run(nclient, job["id"])["status"] == "success"
    time.sleep(0.3)
    assert hooks.posts == []  # successes were not asked for

    runner.exit_code = 1
    failed = _run(nclient, job["id"])
    posts = _wait_posts(hooks, 2)
    assert sorted(url for url, _ in posts) == ["https://hooks.slack.com/services/T000/B000/sekret-token",
                                               "https://ops.example.com/dbt"]  # fmt: skip
    by_url = dict(posts)
    assert "Job nightly failed in shop / qa" in by_url[SLACK]["text"]
    assert by_url["https://ops.example.com/dbt"]["run"]["id"] == failed["id"]

    # Listeners are called again (e.g. at startup for recovered runs): nothing is sent twice.
    for _ in range(2):
        nclient.portal.call(nclient.app.state.notifier.sync, failed["id"])
    assert len(hooks.posts) == 2

    # A channel that fails is logged; the run is unaffected. A deleted channel is dropped from the job.
    hooks.status = 500
    assert nclient.post(f"/api/v1/notification-channels/{hook['id']}/test", headers=AUTH).status_code == 502
    assert nclient.delete(f"/api/v1/notification-channels/{hook['id']}", headers=AUTH).status_code == 204
    assert nclient.get(f"/api/v1/jobs/{job['id']}", headers=AUTH).json()["notify_channel_ids"] == [slack["id"]]


def test_job_notification_settings_are_checked(nclient, tmp_path):
    ids = setup_env(nclient, str(make_repo(tmp_path)))
    body = {"name": "j", "environment_id": ids["environment"]["id"], "steps": [["build"]]}
    r = nclient.post("/api/v1/jobs", headers=AUTH, json={**body, "notify_on": ["sometimes"]})
    assert r.status_code == 422 and "Notify on" in r.text
    r = nclient.post("/api/v1/jobs", headers=AUTH, json={**body, "notify_channel_ids": ["nope"]})
    assert r.status_code == 422 and "channel not found" in r.text
    job = nclient.post("/api/v1/jobs", headers=AUTH, json=body).json()
    assert job["notify_on"] == [] and job["notify_channel_ids"] == []
    r = nclient.patch(f"/api/v1/jobs/{job['id']}", headers=AUTH, json={"notify_on": ["success", "failed"]})
    assert r.json()["notify_on"] == ["failed", "success"]


class FakeSMTP:
    sent: list = []

    def __init__(self, host, port, timeout):  # noqa: ANN001
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *exc):  # noqa: ANN002
        return False

    def starttls(self, context):  # noqa: ANN001
        pass

    def login(self, user, password):  # noqa: ANN001
        pass

    def send_message(self, mail):  # noqa: ANN001
        FakeSMTP.sent.append(mail)


def test_email_channel(nclient, monkeypatch):
    monkeypatch.setattr("app.notifications.send.smtplib.SMTP", FakeSMTP)
    channel = _channel(nclient, name="mail", kind="email", recipients=["a@example.com", "b@example.com"])
    r = nclient.post(f"/api/v1/notification-channels/{channel['id']}/test", headers=AUTH)
    assert r.status_code == 502 and "DBTUI_SMTP_HOST" in r.text  # email not set up yet
    settings = nclient.app.state.settings
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    monkeypatch.setattr(settings, "smtp_from", "dbtui@example.com")
    r = nclient.post(f"/api/v1/notification-channels/{channel['id']}/test", headers=AUTH)
    assert r.status_code == 200, r.text
    mail = FakeSMTP.sent[-1]
    assert mail["To"] == "a@example.com, b@example.com" and mail["Subject"].startswith("[dbtui] Job test-message")
    audit = nclient.get("/api/v1/audit", headers=AUTH).json()
    assert any(e["action"] == "notification_channel.test" for e in audit)
