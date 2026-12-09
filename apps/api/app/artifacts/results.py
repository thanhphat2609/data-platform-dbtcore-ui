"""dbt's run_results.json: what each node did in one dbt command."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .cache import FileCache


@dataclass
class NodeResult:
    unique_id: str
    status: str  # success, error, skipped (models); pass, fail, warn, error (tests)
    execution_time: float
    message: str | None
    failures: int | None
    rows_affected: int | None
    started_at: str | None
    completed_at: str | None


def _result(raw: dict) -> NodeResult:
    timing = {t.get("name"): t for t in raw.get("timing") or []}
    execute = timing.get("execute") or {}
    adapter = raw.get("adapter_response") or {}
    return NodeResult(
        unique_id=raw.get("unique_id", ""),
        status=str(raw.get("status", "")),
        execution_time=float(raw.get("execution_time") or 0),
        message=raw.get("message"),
        failures=raw.get("failures"),
        rows_affected=adapter.get("rows_affected"),
        started_at=execute.get("started_at"),
        completed_at=execute.get("completed_at"),
    )


def parse_results(data: dict) -> list[NodeResult]:
    return [_result(r) for r in data.get("results") or [] if r.get("unique_id")]


_cache: FileCache[list[NodeResult]] = FileCache(lambda p: parse_results(json.loads(p.read_bytes())), size=256)


def load_results(path: Path) -> list[NodeResult]:
    return _cache.get(path) or []
