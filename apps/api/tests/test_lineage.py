"""Lineage and run results, from real dbt 1.9 artifacts of examples/jaffle-mini (tests/fixtures)."""

import json
from pathlib import Path

from app.artifacts.manifest import parse_manifest
from app.artifacts.results import parse_results

from .conftest import AUTH, make_repo, setup_env, wait_finished

FIXTURES = Path(__file__).parent / "fixtures"
MANIFEST = (FIXTURES / "manifest.json").read_text()
RESULTS = json.loads((FIXTURES / "run_results.json").read_text())
CUSTOMERS = "model.jaffle_mini.customers"
UNIQUE_ID_TEST = "test.jaffle_mini.unique_customers_customer_id.c5af1ff4b1"


def _results_with(**statuses) -> str:
    """The fixture's run_results.json with some nodes' status changed: {unique_id: status}."""
    data = json.loads(json.dumps(RESULTS))
    for r in data["results"]:
        if r["unique_id"] in statuses:
            r["status"], r["failures"] = statuses[r["unique_id"]], 3
    return json.dumps(data)


def _run(client, runner, env_id, results=None, tasks=None):
    runner.artifacts = {"manifest.json": MANIFEST, "run_results.json": results or json.dumps(RESULTS)}
    body = {"environment_id": env_id, **({"tasks": tasks} if tasks else {"command": ["build"]})}
    r = client.post("/api/v1/runs", headers=AUTH, json=body)
    return wait_finished(client, r.json()["id"])


def test_manifest_and_results_parse():
    m = parse_manifest(json.loads(MANIFEST))
    assert m.dbt_version.startswith("1.") and m.project == "jaffle_mini"
    graph = {n.id: n for n in m.graph_nodes()}
    assert set(graph) == {
        "seed.jaffle_mini.raw_customers",
        "seed.jaffle_mini.raw_orders",
        "model.jaffle_mini.stg_customers",
        "model.jaffle_mini.stg_orders",
        CUSTOMERS,
        "source.jaffle_mini.app.events",
    }
    assert graph["source.jaffle_mini.app.events"].name == "app.events"
    assert graph[CUSTOMERS].materialized == "table"
    assert sorted(graph[CUSTOMERS].depends_on) == ["model.jaffle_mini.stg_customers", "model.jaffle_mini.stg_orders"]
    assert {t.test_name for t in m.tests_of(CUSTOMERS)} == {"unique", "not_null"}
    rel = [t for t in m.tests_of("model.jaffle_mini.stg_orders") if t.test_name == "relationships"]
    assert rel and rel[0].column_name == "customer_id"
    results = parse_results(RESULTS)
    assert len(results) == 12 and {r.status for r in results} == {"success", "pass"}


def test_lineage_of_an_environment(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    env_id = ids["environment"]["id"]
    empty = client.get(f"/api/v1/environments/{env_id}/lineage", headers=AUTH).json()
    assert empty["nodes"] == [] and empty["run_id"] is None

    first = _run(client, runner, env_id)
    second = _run(client, runner, env_id, _results_with(**{UNIQUE_ID_TEST: "fail"}))
    lineage = client.get(f"/api/v1/environments/{env_id}/lineage", headers=AUTH).json()
    assert lineage["run_id"] == second["id"] and lineage["dbt_version"].startswith("1.")
    nodes = {n["id"]: n for n in lineage["nodes"]}
    assert len(nodes) == 6
    customers = nodes[CUSTOMERS]
    assert customers["last"]["status"] == "success" and customers["last"]["run_id"] == second["id"]
    assert customers["tests"] == {"total": 2, "passed": 1, "failed": 1, "warned": 0}
    assert nodes["model.jaffle_mini.stg_orders"]["tests"]["passed"] == 3
    assert nodes["source.jaffle_mini.app.events"]["last"] is None  # never run

    detail = client.get(f"/api/v1/environments/{env_id}/lineage/node", params={"id": CUSTOMERS}, headers=AUTH)
    assert detail.status_code == 200, detail.text
    d = detail.json()
    assert d["path"] == "models/marts/customers.sql" and "ref(" in d["raw_code"]
    assert sorted(d["parents"]) == ["model.jaffle_mini.stg_customers", "model.jaffle_mini.stg_orders"]
    assert d["children"] == []
    failing = [t for t in d["tests"] if t["last"]["status"] == "fail"]
    assert [t["test_name"] for t in failing] == ["unique"] and failing[0]["last"]["failures"] == 3
    assert [h["run_id"] for h in d["history"]] == [second["id"], first["id"]]
    missing = client.get(f"/api/v1/environments/{env_id}/lineage/node", params={"id": "model.x.y"}, headers=AUTH)
    assert missing.status_code == 404
    assert client.get("/api/v1/environments/nope/lineage", headers=AUTH).status_code == 404


def test_run_results_per_task(client, runner, tmp_path):
    ids = setup_env(client, str(make_repo(tmp_path)))
    tasks = [{"key": "build", "command": ["build"]}, {"key": "test", "command": ["test"], "depends_on": ["build"]}]
    run = _run(client, runner, ids["environment"]["id"], tasks=tasks)
    out = client.get(f"/api/v1/runs/{run['id']}/results", headers=AUTH).json()
    assert out["available"] and {r["task"] for r in out["results"]} == {"build", "test"}
    customers = next(r for r in out["results"] if r["unique_id"] == CUSTOMERS and r["task"] == "build")
    assert customers["name"] == "customers" and customers["resource_type"] == "model"
    assert customers["status"] == "success" and customers["execution_time"] > 0

    runner.artifacts = {}
    r = client.post("/api/v1/runs", headers=AUTH, json={"environment_id": ids["environment"]["id"]})
    bare = wait_finished(client, r.json()["id"])
    assert client.get(f"/api/v1/runs/{bare['id']}/results", headers=AUTH).json() == {
        "run_id": bare["id"],
        "available": False,
        "results": [],
    }
