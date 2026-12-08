"""The Runner abstraction: the only place that knows *how* a dbt run is executed.

The API and scheduler depend on this interface, never on Docker directly. Today there is a
single implementation (``DockerRunner``, containers on one VM). Moving to Kubernetes or remote
workers later means adding another implementation of ``Runner``; nothing else changes.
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


@dataclass(frozen=True)
class RunSpec:
    run_id: str
    project_dir: str  # host path of the checked-out dbt project
    command: list[str]  # e.g. ["build", "--select", "tag:daily"]
    env: dict[str, str] = field(default_factory=dict)  # profiles.yml env_var() values
    timeout_seconds: int = 3600


@dataclass(frozen=True)
class RunResult:
    status: RunStatus
    exit_code: int | None = None


class Runner(Protocol):
    async def start(self, spec: RunSpec) -> None:
        """Begin executing ``spec``. Returns once the run has been started, not finished."""

    def logs(self, run_id: str) -> AsyncIterator[str]:
        """Yield log lines as they are produced; ends when the run ends."""

    async def wait(self, run_id: str) -> RunResult:
        """Block until the run ends and return its outcome."""

    async def cancel(self, run_id: str) -> None:
        """Stop a running run. A no-op if it already ended."""
