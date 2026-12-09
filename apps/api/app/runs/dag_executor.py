"""Runs a run's tasks in dependency order, independent ones in parallel. Knows nothing of dbt or Docker.

- A task starts once every task it depends on has succeeded, and a slot is free (``max_parallel``).
- When a task fails, every task downstream of it becomes ``upstream_failed``; other branches go on.
- Once ``stopped()`` is true (cancel, timeout), no task starts; tasks not started become ``cancelled``.

``run_task(key)`` executes one task (retries included) and returns its final status.
``on_status(key, status)`` is called for every status change, to store and log it.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

PENDING = "pending"
RUNNING = "running"
SUCCESS = "success"
FAILED = "failed"
UPSTREAM_FAILED = "upstream_failed"
CANCELLED = "cancelled"
FINISHED = (SUCCESS, FAILED, UPSTREAM_FAILED, CANCELLED)


def downstream_of(key: str, depends_on: dict[str, list[str]]) -> set[str]:
    """Every task that depends on ``key``, directly or not."""
    found: set[str] = set()
    frontier = [key]
    while frontier:
        current = frontier.pop()
        for other, deps in depends_on.items():
            if current in deps and other not in found:
                found.add(other)
                frontier.append(other)
    return found


async def execute_dag(
    depends_on: dict[str, list[str]],
    run_task: Callable[[str], Awaitable[str]],
    on_status: Callable[[str, str], Awaitable[None]],
    max_parallel: int,
    stopped: Callable[[], bool],
) -> dict[str, str]:
    """Run all tasks; returns each task's final status. ``depends_on`` keeps the display order."""
    status = {key: PENDING for key in depends_on}
    running: dict[asyncio.Task[str], str] = {}

    async def mark(keys: list[str], value: str) -> None:
        for key in keys:
            status[key] = value
            await on_status(key, value)

    try:
        while True:
            if not stopped():
                ready = [
                    k
                    for k, deps in depends_on.items()
                    if status[k] == PENDING and all(status[d] == SUCCESS for d in deps)
                ]
                for key in ready[: max(0, max_parallel - len(running))]:
                    await mark([key], RUNNING)
                    running[asyncio.create_task(run_task(key), name=f"task-{key}")] = key
            if not running:
                break
            done, _ = await asyncio.wait(running, return_when=asyncio.FIRST_COMPLETED)
            for task in done:
                key = running.pop(task)
                result = task.result() if not task.cancelled() else CANCELLED
                await mark([key], result)
                if result != SUCCESS:
                    blocked = [k for k in downstream_of(key, depends_on) if status[k] == PENDING]
                    await mark(blocked, UPSTREAM_FAILED if result == FAILED else CANCELLED)
    finally:
        for task in running:  # only when this coroutine itself is cancelled
            task.cancel()
    await mark([k for k, v in status.items() if v == PENDING], CANCELLED)
    return status


def overall(statuses: dict[str, str]) -> str:
    """The run's outcome: failed if any task failed, cancelled if any was cancelled, else success."""
    values = set(statuses.values())
    if values & {FAILED, UPSTREAM_FAILED}:
        return FAILED
    if CANCELLED in values:
        return CANCELLED
    return SUCCESS
