"""The Studio terminal: parsing a command line, running it on the working copy, following and cancelling it."""

import time

import pytest

from app.studio.commands import parse_command

from .conftest import make_repo, setup_env
from .users_support import add_user, setup_admin


def test_parse_command_keeps_dbt_arguments_and_refuses_the_rest():
    assert parse_command("dbt build -s 'tag:nightly orders+' --full-refresh") == [
        "build",
        "-s",
        "tag:nightly orders+",
        "--full-refresh",
    ]
    assert parse_command("  run --select orders ") == ["run", "--select", "orders"]
    for line, message in [
        ("", "Type a dbt command"),
        ("dbt", "subcommand"),
        ("dbt build\nrm -rf /", "one line"),
        ("dbt build -s 'orders", "Cannot read"),
        ("dbt build --target prod", "set by the Studio"),
        ("dbt build --profiles-dir=/etc", "set by the Studio"),
        ("dbt build -t prod", "set by the Studio"),
        ("bash -c id", "dbt"),
        ("dbt init", "init"),
    ]:
        with pytest.raises(ValueError, match=message):
            parse_command(line)


def _ready(client, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    admin = setup_admin(client)
    dev = add_user(client, admin, "ana@example.com", "developer")
    base = f"/api/v1/studio/{ids['project']['id']}"
    body = {"branch": "feature/x", "create_from": "main", "environment_id": ids["environment"]["id"]}
    r = client.put(base, headers=dev, json=body)
    assert r.status_code == 200, r.text
    return admin, dev, base


def _wait(client, url, headers, timeout=15):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        out = client.get(url, headers=headers).json()
        if out["status"] != "running":
            return out
        time.sleep(0.05)
    raise AssertionError("the command did not finish")


def _logs(client, url, headers) -> str:
    with client.stream("GET", f"{url}/logs", headers=headers) as r:
        assert r.status_code == 200
        return "".join(r.iter_text())


def test_a_command_runs_in_the_working_copy_with_the_dev_schema(client, tmp_path, runner):
    admin, dev, base = _ready(client, tmp_path)
    runner.lines = ["Running with dbt=1.9.0", "1 of 1 OK created sql view model dbt_ana.orders"]
    r = client.post(f"{base}/commands", headers=dev, json={"command": "dbt build -s orders+"})
    assert r.status_code == 202, r.text
    cmd = r.json()
    assert cmd["command"] == ["build", "-s", "orders+"] and cmd["branch"] == "feature/x"
    assert cmd["dev_schema"] == "dbt_ana"
    url = f"{base}/commands/{cmd['id']}"
    done = _wait(client, url, dev)
    assert done["status"] == "success" and done["exit_code"] == 0 and done["finished_at"]

    spec = runner.specs[-1]
    assert spec.command == ["build", "-s", "orders+"]
    studio = client.app.state.studio
    assert spec.project_dir.startswith(str(studio.settings.workspace_path / "studio"))
    assert "schema: dbt_ana" in runner.seen_profiles[-1]
    text = _logs(client, url, dev)
    assert "dbt build -s orders+" in text and "created sql view model" in text and "event: end" in text

    history = client.get(f"{base}/commands", headers=dev).json()
    assert [c["id"] for c in history] == [cmd["id"]]
    audit = client.get("/api/v1/audit", headers=admin).json()
    assert any(e["action"] == "studio.command" and "dbt build -s orders+" in e["detail"] for e in audit)


def test_failed_and_refused_commands(client, tmp_path, runner):
    admin, dev, base = _ready(client, tmp_path)
    r = client.post(f"{base}/commands", headers=dev, json={"command": "dbt run --target prod"})
    assert r.status_code == 422 and "set by the Studio" in r.text
    runner.exit_codes = {"test": 1}
    cid = client.post(f"{base}/commands", headers=dev, json={"command": "test"}).json()["id"]
    done = _wait(client, f"{base}/commands/{cid}", dev)
    assert done["status"] == "failed" and done["exit_code"] == 1 and "code 1" in done["error"]
    # Commands are personal: another developer sees neither the command nor its output.
    other = add_user(client, admin, "duc@example.com", "developer")
    assert client.get(f"{base}/commands/{cid}", headers=other).status_code == 404
    assert client.get(f"{base}/commands/{cid}/logs", headers=other).status_code == 404
    assert client.get(f"{base}/commands", headers=other).json() == []


def test_one_command_at_a_time_and_cancel(client, tmp_path, runner):
    _, dev, base = _ready(client, tmp_path)
    runner.block = True
    cid = client.post(f"{base}/commands", headers=dev, json={"command": "build"}).json()["id"]
    for _ in range(200):
        if runner.specs:
            break
        time.sleep(0.02)
    busy = client.post(f"{base}/commands", headers=dev, json={"command": "run"})
    assert busy.status_code == 409
    assert client.post(f"{base}/compile", headers=dev, json={"sql": "select 1"}).status_code == 409
    assert client.post(f"{base}/pull", headers=dev).status_code == 409
    assert client.post(f"{base}/commands/{cid}/cancel", headers=dev).status_code == 200
    done = _wait(client, f"{base}/commands/{cid}", dev)
    assert done["status"] == "cancelled"
    assert client.post(f"{base}/commands/{cid}/cancel", headers=dev).status_code == 409
    runner.block = False
    again = client.post(f"{base}/commands", headers=dev, json={"command": "run"})
    assert again.status_code == 202
    assert _wait(client, f"{base}/commands/{again.json()['id']}", dev)["status"] == "success"


def test_needs_an_opened_working_copy_and_an_environment(client, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    admin = setup_admin(client)
    dev = add_user(client, admin, "ana@example.com", "developer")
    viewer = add_user(client, admin, "vi@example.com", "viewer")
    base = f"/api/v1/studio/{ids['project']['id']}"
    assert client.post(f"{base}/commands", headers=viewer, json={"command": "build"}).status_code == 403
    assert client.post(f"{base}/commands", headers=dev, json={"command": "build"}).status_code == 409
    client.put(base, headers=dev, json={"branch": "feature/x", "create_from": "main"})
    r = client.post(f"{base}/commands", headers=dev, json={"command": "build"})
    assert r.status_code == 409 and "environment" in r.text


def test_commands_a_restart_interrupted_end_as_failed(client, tmp_path, runner):
    _, dev, base = _ready(client, tmp_path)
    runner.block = True
    cid = client.post(f"{base}/commands", headers=dev, json={"command": "build"}).json()["id"]
    client.app.state.terminal.recover_interrupted()  # as the next process would at startup
    out = client.get(f"{base}/commands/{cid}", headers=dev).json()
    assert out["status"] == "failed" and out["error"].startswith("Interrupted")
    client.post(f"{base}/commands/{cid}/cancel", headers=dev)
