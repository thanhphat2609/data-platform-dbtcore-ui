"""The Runner abstraction: the only place that knows *how* a dbt run is executed.

The API and run manager depend on this interface, never on Docker directly. Today there is
a single implementation (``DockerRunner``, containers on one VM). Moving to Kubernetes or
remote workers later means adding another implementation of ``Runner``; nothing else changes.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol


class RunStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def finished(self) -> bool:
        return self in (RunStatus.SUCCESS, RunStatus.FAILED, RunStatus.CANCELLED)


@dataclass(frozen=True)
class RunSpec:
    run_id: str
    project_dir: str  # absolute host path of the dbt project (holds dbt_project.yml)
    command: list[str]  # dbt arguments, e.g. ["build", "--select", "tag:daily"]
    image: str  # dbt image for the connection's adapter; its entrypoint is `dbt`
    profiles_dir: str  # absolute host path of the folder holding the generated profiles.yml
    env: dict[str, str] = field(default_factory=dict)  # secrets: passed by name, never in argv


@dataclass(frozen=True)
class RunResult:
    exit_code: int


class Runner(Protocol):
    async def start(self, spec: RunSpec) -> None:
        """Begin executing ``spec``. Returns once started, not finished."""

    def logs(self, run_id: str) -> AsyncIterator[str]:
        """Yield output lines as they are produced; ends when the run's output ends."""

    async def wait(self, run_id: str) -> RunResult:
        """Block until the run ends. Releases the runner's resources for that run."""

    async def cancel(self, run_id: str) -> None:
        """Stop a run. A no-op if it is not running."""
