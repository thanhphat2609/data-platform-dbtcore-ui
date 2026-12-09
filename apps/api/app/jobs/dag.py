"""Tasks of a job: validation, ordering, and conversion from the older linear ``steps``.

A task is one dbt command with a unique key and the keys it depends on, like an Airflow task:

    {"key": "staging", "command": ["run", "-s", "staging"], "depends_on": ["seed"],
     "retries": 1, "retry_delay_seconds": 30}

Tasks form a directed acyclic graph. Independent tasks may run in parallel.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from ..validation import check_dbt_command

TASK_KEY = re.compile(r"^[a-z0-9][a-z0-9_-]{0,39}$")
MAX_TASKS = 30
MAX_RETRIES = 3
MAX_RETRY_DELAY = 600
MAX_PARALLEL = 8
AUTO_DEPS_KEY = "auto-deps"  # added before the roots when the project has packages


class CycleError(ValueError):
    pass


def find_cycle(edges: Mapping[str, Iterable[str]]) -> list[str] | None:
    """A cycle in ``node -> its dependencies`` as a list of nodes, or None. Iterative DFS."""
    color: dict[str, int] = {}  # 1 = on the stack, 2 = done
    for root in edges:
        if color.get(root):
            continue
        stack: list[tuple[str, Iterable[str]]] = [(root, iter(edges.get(root, ())))]
        path = [root]
        color[root] = 1
        while stack:
            node, deps = stack[-1]
            nxt = next(deps, None)
            if nxt is None:
                color[node] = 2
                stack.pop()
                path.pop()
            elif color.get(nxt) == 1:
                return path[path.index(nxt) :] + [nxt]
            elif not color.get(nxt):
                color[nxt] = 1
                stack.append((nxt, iter(edges.get(nxt, ()))))
                path.append(nxt)
    return None


def topo_order(tasks: list[dict]) -> list[str]:
    """Task keys so that every task comes after its dependencies; ties keep the given order."""
    remaining = {t["key"]: set(t["depends_on"]) for t in tasks}
    order: list[str] = []
    while remaining:
        ready = [t["key"] for t in tasks if t["key"] in remaining and not remaining[t["key"]]]
        if not ready:
            raise CycleError("Tasks depend on each other in a cycle")
        for key in ready:
            del remaining[key]
            order.append(key)
        for deps in remaining.values():
            deps.difference_update(ready)
    return order


def check_tasks(tasks: list[Mapping]) -> list[dict]:
    """Validate and normalize tasks. Raises ValueError with a message for the user."""
    if not tasks:
        raise ValueError("Give at least one task")
    if len(tasks) > MAX_TASKS:
        raise ValueError(f"At most {MAX_TASKS} tasks")
    out: list[dict] = []
    keys: set[str] = set()
    for raw in tasks:
        key = str(raw.get("key", "")).strip()
        if not TASK_KEY.match(key) or key == AUTO_DEPS_KEY:
            raise ValueError(f"Task key '{key}': use 1-40 lowercase letters, digits, '-' or '_'")
        if key in keys:
            raise ValueError(f"Two tasks are named '{key}'")
        keys.add(key)
        retries = int(raw.get("retries", 0) or 0)
        delay = int(raw.get("retry_delay_seconds", 30) if raw.get("retry_delay_seconds") is not None else 30)
        if not 0 <= retries <= MAX_RETRIES:
            raise ValueError(f"Task '{key}': retries must be 0 to {MAX_RETRIES}")
        if not 0 <= delay <= MAX_RETRY_DELAY:
            raise ValueError(f"Task '{key}': retry delay must be 0 to {MAX_RETRY_DELAY} seconds")
        out.append(
            {
                "key": key,
                "command": check_dbt_command(list(raw.get("command") or [])),
                "depends_on": list(dict.fromkeys(str(d) for d in raw.get("depends_on") or [])),
                "retries": retries,
                "retry_delay_seconds": delay,
            }
        )
    for task in out:
        for dep in task["depends_on"]:
            if dep == task["key"]:
                raise ValueError(f"Task '{dep}' cannot depend on itself")
            if dep not in keys:
                raise ValueError(f"Task '{task['key']}' depends on '{dep}', which is not a task of this job")
    cycle = find_cycle({t["key"]: t["depends_on"] for t in out})
    if cycle:
        raise CycleError("Tasks depend on each other in a cycle: " + " → ".join(cycle))
    return out


def tasks_from_steps(steps: list[list[str]]) -> list[dict]:
    """Linear steps as a chain of tasks, keyed by their dbt subcommand (``build``, ``build-2``...)."""
    tasks: list[dict] = []
    used: dict[str, int] = {}
    for step in steps:
        base = step[0] if step and TASK_KEY.match(step[0]) else "step"
        used[base] = used.get(base, 0) + 1
        key = base if used[base] == 1 else f"{base}-{used[base]}"
        tasks.append(
            {
                "key": key,
                "command": list(step),
                "depends_on": [tasks[-1]["key"]] if tasks else [],
                "retries": 0,
                "retry_delay_seconds": 30,
            }
        )
    return tasks


def steps_of(tasks: list[dict]) -> list[list[str]]:
    """Commands in dependency order (for older clients that read ``steps``)."""
    by_key = {t["key"]: t for t in tasks}
    return [by_key[k]["command"] for k in topo_order(tasks)]
