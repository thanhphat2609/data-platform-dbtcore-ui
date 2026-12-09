"""Task DAGs: validation, ordering, and the executor (no dbt, no database)."""

import asyncio

import pytest

from app.jobs.dag import CycleError, check_tasks, find_cycle, steps_of, tasks_from_steps, topo_order
from app.runs.dag_executor import downstream_of, execute_dag, overall


def T(key, *deps, command=("build",)):  # noqa: N802
    return {"key": key, "command": list(command), "depends_on": list(deps)}


def test_check_tasks_normalizes_and_orders():
    tasks = check_tasks([T("marts", "stg", "seed"), T("seed", command=["seed"]), T("stg", "seed")])
    assert tasks[0] == {
        "key": "marts",
        "command": ["build"],
        "depends_on": ["stg", "seed"],
        "retries": 0,
        "retry_delay_seconds": 30,
    }
    assert topo_order(tasks) == ["seed", "stg", "marts"]
    assert steps_of(tasks) == [["seed"], ["build"], ["build"]]


@pytest.mark.parametrize(
    ("tasks", "message"),
    [
        ([], "at least one task"),
        ([T("Bad Key")], "lowercase"),
        ([T("auto-deps")], "lowercase"),
        ([T("a"), T("a")], "Two tasks"),
        ([T("a", "a")], "itself"),
        ([T("a", "nope")], "not a task"),
        ([T("a", "c"), T("b", "a"), T("c", "b")], "cycle: a → c → b → a"),
        ([{**T("a"), "retries": 9}], "retries"),
        ([T("a", command=["rm"])], "Unsupported dbt command"),
    ],
)
def test_check_tasks_rejects(tasks, message):
    with pytest.raises(ValueError, match=message):
        check_tasks(tasks)


def test_cycle_error_is_a_value_error():
    with pytest.raises(CycleError):
        check_tasks([T("a", "b"), T("b", "a")])
    assert find_cycle({"a": ["b"], "b": []}) is None


def test_steps_become_a_chain_with_unique_keys():
    tasks = tasks_from_steps([["seed"], ["build"], ["build", "-s", "x"]])
    assert [(t["key"], t["depends_on"]) for t in tasks] == [("seed", []), ("build", ["seed"]), ("build-2", ["build"])]


def run_dag(graph, results=None, max_parallel=2, stop_after=None):
    """Run a graph with tasks that take 10 ms; returns (statuses, start order, peak parallel)."""
    started, active, peak, changes = [], [0], [0], []

    async def run_task(key):
        started.append(key)
        active[0] += 1
        peak[0] = max(peak[0], active[0])
        await asyncio.sleep(0.01)
        active[0] -= 1
        return (results or {}).get(key, "success")

    async def on_status(key, status):
        changes.append((key, status))

    def stopped():
        return stop_after is not None and len(started) >= stop_after

    statuses = asyncio.run(execute_dag(graph, run_task, on_status, max_parallel, stopped))
    return statuses, started, peak[0]


def test_independent_tasks_run_in_parallel_up_to_the_limit():
    graph = {"seed": [], "a": ["seed"], "b": ["seed"], "c": ["seed"], "end": ["a", "b", "c"]}
    statuses, started, peak = run_dag(graph, max_parallel=2)
    assert set(statuses.values()) == {"success"}
    assert started[0] == "seed" and started[-1] == "end" and peak == 2
    _, _, peak = run_dag(graph, max_parallel=8)
    assert peak == 3


def test_a_failure_blocks_only_its_downstream():
    graph = {"seed": [], "a": ["seed"], "a2": ["a"], "b": ["seed"], "end": ["a2", "b"]}
    statuses, started, _ = run_dag(graph, results={"a": "failed"})
    assert statuses == {
        "seed": "success",
        "a": "failed",
        "a2": "upstream_failed",
        "b": "success",
        "end": "upstream_failed",
    }
    assert "b" in started and overall(statuses) == "failed"
    assert downstream_of("a", graph) == {"a2", "end"}


def test_stopping_cancels_what_has_not_started():
    statuses, started, _ = run_dag({"a": [], "b": ["a"], "c": ["b"]}, max_parallel=1, stop_after=1)
    assert started == ["a"] and statuses == {"a": "success", "b": "cancelled", "c": "cancelled"}
    assert overall(statuses) == "cancelled"
