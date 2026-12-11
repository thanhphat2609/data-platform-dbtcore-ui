"""Studio compile and preview: the dbt command, its profile, and reading dbt's JSON events."""

import json

from app.studio.events import read_events

from .conftest import make_repo, setup_env
from .users_support import add_user, setup_admin


def event(name: str, level: str = "info", msg: str = "", **data) -> str:
    return json.dumps({"info": {"name": name, "level": level, "msg": msg}, "data": data})


# Shapes as printed by dbt 1.9 with --log-format json (see the Studio ADR).
COMPILED = event("CompiledNode", compiled='select id from "analytics"."dbt_ana"."raw"', node_name="orders")
SHOWN = event(
    "ShowNode",
    node_name="orders",
    output_format="json",
    preview=json.dumps([{"id": 1, "status": "done"}, {"id": 2, "status": None, "extra": True}]),
)
FAILED = event(
    "MainEncounteredError",
    "error",
    msg="Encountered an error",
    exc="Compilation Error\n  Model 'model.shop.orders' depends on a node named 'nope' which was not found",
)


def test_reading_dbt_events():
    out = read_events(["Pulling image...", event("FoundStats", msg="3 models"), COMPILED])
    assert out.compiled.startswith("select id") and out.errors == [] and out.log == ["Pulling image...", "3 models"]
    shown = read_events([SHOWN])
    assert shown.columns == ["id", "status", "extra"]
    assert shown.rows == [[1, "done", None], [2, None, True]]
    failed = read_events([FAILED, "{not json"])
    assert failed.errors[0].startswith("Compilation Error") and failed.compiled is None
    assert read_events([event("ShowNode", preview="not json")]).rows == []


def _ready(client, tmp_path, runner):
    repo = make_repo(tmp_path)
    (repo / "README.md").write_text("hi")
    ids = setup_env(client, str(repo))
    admin = setup_admin(client)
    dev = add_user(client, admin, "ana@example.com", "developer")
    base = f"/api/v1/studio/{ids['project']['id']}"
    r = client.put(base, headers=dev, json={"branch": "feature/x", "create_from": "main"})
    assert r.status_code == 200, r.text
    client.put(f"{base}/file", params={"path": "analytics/models/orders.sql"}, headers=dev, json={"content": "1"})
    return ids, dev, base


def test_compile_needs_an_environment_then_runs_in_the_working_copy(client, tmp_path, runner):
    ids, dev, base = _ready(client, tmp_path, runner)
    body = {"path": "analytics/models/orders.sql"}
    r = client.post(f"{base}/compile", headers=dev, json=body)
    assert r.status_code == 409 and "environment" in r.text
    client.put(
        base,
        headers=dev,
        json={"branch": "feature/x", "environment_id": ids["environment"]["id"], "dev_schema": "dbt_ana"},
    )

    runner.lines = [event("FoundStats", msg="1 model"), COMPILED]
    r = client.post(f"{base}/compile", headers=dev, json=body)
    assert r.status_code == 200, r.text
    assert r.json()["ok"] and r.json()["compiled"].startswith("select id")
    spec = runner.specs[-1]
    assert spec.command == [
        "--log-format",
        "json",
        "compile",
        "--select",
        "path:models/orders.sql",
        "--indirect-selection",
        "empty",
    ]
    root = client.app.state.studio.root(
        client.get("/api/v1/auth/me", headers=dev).json()["user"]["id"], ids["project"]["id"]
    )
    assert spec.project_dir == str(root / "analytics") and spec.run_id.startswith("studio-")
    # The person's own schema; the password reaches the container by name only.
    profile = runner.seen_profiles[-1]
    assert "schema: dbt_ana" in profile and "s3cret-pw" not in profile
    assert "s3cret-pw" not in " ".join(spec.command) and "s3cret-pw" in spec.env.values()
    assert not (root.parent / "dbt").exists() or not any((root.parent / "dbt").iterdir())  # profiles deleted


def test_preview_a_model_or_a_query_and_report_errors(client, tmp_path, runner):
    ids, dev, base = _ready(client, tmp_path, runner)
    client.put(base, headers=dev, json={"branch": "feature/x", "environment_id": ids["environment"]["id"]})

    runner.lines = [SHOWN]
    r = client.post(f"{base}/preview", headers=dev, json={"path": "analytics/models/orders.sql", "limit": 5}).json()
    assert r["ok"] and r["columns"] == ["id", "status", "extra"] and len(r["rows"]) == 2
    assert runner.specs[-1].command[2:] == [
        "show",
        "--select",
        "path:models/orders.sql",
        "--indirect-selection",
        "empty",
        "--limit",
        "5",
        "--output",
        "json",
    ]
    sql = "select * from {{ ref('orders') }}"
    client.post(f"{base}/preview", headers=dev, json={"sql": sql})
    assert runner.specs[-1].command[2:5] == ["show", "--inline", sql]

    runner.lines, runner.exit_code = [FAILED], 1
    r = client.post(f"{base}/compile", headers=dev, json={"sql": "select {{ ref('nope') }}"}).json()
    assert not r["ok"] and "depends on a node named 'nope'" in r["errors"][0]
    runner.lines = ["docker: image not found"]
    r = client.post(f"{base}/compile", headers=dev, json={"sql": "select 1"}).json()
    assert r["errors"] == ["dbt exited with code 1"] and r["log"] == ["docker: image not found"]

    count = len(runner.specs)
    for bad in ({"path": "README.md"}, {"path": "../x.sql"}, {"path": "analytics/dbt_project.yml"}, {"sql": "  "}, {}):
        assert client.post(f"{base}/compile", headers=dev, json=bad).status_code == 422, bad
    assert client.post(f"{base}/preview", headers=dev, json={"sql": "select 1", "limit": 5000}).status_code == 422
    assert len(runner.specs) == count  # nothing started


def test_packages_are_installed_once_before_compiling(client, tmp_path, runner):
    ids, dev, base = _ready(client, tmp_path, runner)
    client.put(base, headers=dev, json={"branch": "feature/x", "environment_id": ids["environment"]["id"]})
    content = "packages:\n  - package: dbt-labs/dbt_utils\n    version: 1.3.0\n"
    client.put(f"{base}/file", params={"path": "analytics/packages.yml"}, headers=dev, json={"content": content})
    runner.lines = [COMPILED]
    client.post(f"{base}/compile", headers=dev, json={"sql": "select 1"})
    assert [s.command[2] for s in runner.specs] == ["deps", "compile"]


def test_a_query_with_its_own_limit_or_semicolon_is_previewed_as_written(client, tmp_path, runner):
    """dbt show appends ``limit N`` after the query: a query ending in LIMIT or ; would become invalid SQL."""
    ids, dev, base = _ready(client, tmp_path, runner)
    client.put(base, headers=dev, json={"branch": "feature/x", "environment_id": ids["environment"]["id"]})
    runner.lines = [SHOWN]

    def shown(sql: str) -> list[str]:
        client.post(f"{base}/preview", headers=dev, json={"sql": sql, "limit": 7})
        return runner.specs[-1].command[2:]

    assert shown("select id from t limit 5;") == [
        "show",
        "--inline",
        "select id from t limit 5",
        "--limit",
        "-1",
        "--output",
        "json",
    ]
    assert shown("select id from t order by id LIMIT 5 OFFSET 10")[-3:] == ["-1", "--output", "json"]
    assert shown("select id from t")[-3:] == ["7", "--output", "json"]  # no limit of its own: the row limit applies
    assert shown("select id from t -- limit 5\n")[-3:] == ["7", "--output", "json"]
    assert shown("select * from t where id in (select id from u limit 3)")[-3:] == ["7", "--output", "json"]
    assert shown("select id from t limit 5 -- top five\n")[-3:] == ["-1", "--output", "json"]
    assert shown("select id from t; -- done")[1:3] == ["--inline", "select id from t"]

    # A model file that ends with a LIMIT is the same.
    client.put(
        f"{base}/file",
        params={"path": "analytics/models/top.sql"},
        headers=dev,
        json={"content": "select 1 as id\nlimit 10\n"},
    )
    client.post(f"{base}/preview", headers=dev, json={"path": "analytics/models/top.sql", "limit": 7})
    assert runner.specs[-1].command[-3:] == ["-1", "--output", "json"]
