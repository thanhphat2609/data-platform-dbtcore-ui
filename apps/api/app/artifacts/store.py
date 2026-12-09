"""Where a run's dbt artifacts are kept, and reading them back.

The orchestrator copies each task's ``run_results.json`` and ``manifest.json`` to
``<artifacts>/<run id>/<task>/``, and the latest of each to ``<artifacts>/<run id>/``.
Runs from before task DAGs only have the latter.
"""

from __future__ import annotations

from pathlib import Path

from .manifest import Manifest, load_manifest
from .results import NodeResult, load_results


class RunArtifacts:
    def __init__(self, root: Path, run_id: str, task_keys: list[str]) -> None:
        self._dir = root / run_id
        self._tasks = task_keys

    @property
    def exists(self) -> bool:
        return self._dir.is_dir()

    def manifest(self) -> Manifest | None:
        return load_manifest(self._dir / "manifest.json")

    def results(self) -> list[tuple[str | None, NodeResult]]:
        """Each node result with the task that produced it, in task order."""
        out: list[tuple[str | None, NodeResult]] = []
        per_task = [k for k in self._tasks if (self._dir / k / "run_results.json").is_file()]
        if per_task:
            for key in per_task:
                out += [(key, r) for r in load_results(self._dir / key / "run_results.json")]
        else:
            out += [(None, r) for r in load_results(self._dir / "run_results.json")]
        return out

    def latest_by_node(self) -> dict[str, tuple[str | None, NodeResult]]:
        """The last result of each node in this run (a later task wins, e.g. a retry or a test after build)."""
        return {r.unique_id: (task, r) for task, r in self.results()}
