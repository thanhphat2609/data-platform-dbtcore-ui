"""Lineage of an environment and results of a run, built from stored dbt artifacts.

The graph comes from the newest manifest among the environment's recent runs (pull request runs
excluded: they build other code into other schemas). Each node's status is its newest result in
those runs, so a model built yesterday and tested today shows both.
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Run
from ..runner.base import RunStatus
from ..runs.tasks_store import tasks_of_runs
from .manifest import Manifest, Node
from .results import NodeResult
from .schemas import (
    ColumnOut,
    History,
    LastResult,
    Lineage,
    LineageNode,
    NodeDetail,
    RunResultOut,
    RunResults,
    TestOut,
    TestSummary,
)
from .store import RunArtifacts

RECENT_RUNS = 30


def _recent(s: Session, root: Path, env_id: str) -> list[tuple[Run, RunArtifacts]]:
    finished = [RunStatus.SUCCESS, RunStatus.FAILED, RunStatus.CANCELLED]
    q = (
        select(Run)
        .where(Run.environment_id == env_id, Run.pull_request.is_(None), Run.status.in_(finished))
        .order_by(Run.created_at.desc())
        .limit(RECENT_RUNS)
    )
    runs = list(s.scalars(q))
    tasks = tasks_of_runs(s, [r.id for r in runs])
    out = [(r, RunArtifacts(root, r.id, [t.key for t in tasks[r.id]])) for r in runs]
    return [(r, a) for r, a in out if a.exists]


def _last(run: Run, task: str | None, r: NodeResult) -> LastResult:
    return LastResult(
        status=r.status,
        run_id=run.id,
        task=task,
        finished_at=run.finished_at,
        execution_time=round(r.execution_time, 3),
        message=r.message,
        failures=r.failures,
    )


def _latest(recent: list[tuple[Run, RunArtifacts]]) -> dict[str, LastResult]:
    latest: dict[str, LastResult] = {}
    for run, artifacts in recent:  # newest run first: keep the first result seen per node
        for node_id, (task, result) in artifacts.latest_by_node().items():
            latest.setdefault(node_id, _last(run, task, result))
    return latest


def _summary(tests: list[Node], latest: dict[str, LastResult]) -> TestSummary:
    out = TestSummary(total=len(tests))
    for t in tests:
        status = latest[t.id].status if t.id in latest else None
        out.passed += status == "pass"
        out.failed += status in ("fail", "error")
        out.warned += status == "warn"
    return out


def _graph_node(m: Manifest, n: Node, latest: dict[str, LastResult]) -> LineageNode:
    return LineageNode(
        id=n.id,
        name=n.name,
        resource_type=n.resource_type,
        package=n.package,
        materialized=n.materialized,
        tags=n.tags,
        depends_on=[d for d in n.depends_on if d in m.nodes and m.nodes[d].resource_type != "test"],
        last=latest.get(n.id),
        tests=_summary(m.tests_of(n.id), latest),
    )


def _manifest(recent: list[tuple[Run, RunArtifacts]]) -> tuple[Run | None, Manifest | None]:
    for run, artifacts in recent:
        manifest = artifacts.manifest()
        if manifest:
            return run, manifest
    return None, None


def lineage(s: Session, root: Path, env_id: str) -> Lineage:
    recent = _recent(s, root, env_id)
    run, m = _manifest(recent)
    if m is None:
        return Lineage(environment_id=env_id, run_id=None, generated_at=None, dbt_version=None, nodes=[])
    latest = _latest(recent)
    return Lineage(
        environment_id=env_id,
        run_id=run.id,
        generated_at=m.generated_at,
        dbt_version=m.dbt_version,
        nodes=[_graph_node(m, n, latest) for n in m.graph_nodes()],
    )


def node_detail(s: Session, root: Path, env_id: str, node_id: str) -> NodeDetail | None:
    recent = _recent(s, root, env_id)
    _, m = _manifest(recent)
    if m is None or node_id not in m.nodes or m.nodes[node_id].resource_type == "test":
        return None
    n, latest = m.nodes[node_id], _latest(recent)
    tests = m.tests_of(node_id)
    history = []
    for run, artifacts in recent:
        hit = artifacts.latest_by_node().get(node_id)
        if hit:
            history.append(
                History(
                    run_id=run.id,
                    created_at=run.created_at,
                    status=hit[1].status,
                    execution_time=round(hit[1].execution_time, 3),
                )
            )
    graph = m.graph_nodes()
    return NodeDetail(
        node=_graph_node(m, n, latest),
        path=n.path,
        description=n.description,
        relation=n.relation,
        columns=[
            ColumnOut(
                name=c.name,
                description=c.description,
                data_type=c.data_type,
                tests=[t.id for t in tests if t.column_name == c.name],
            )
            for c in n.columns
        ],
        tests=[
            TestOut(id=t.id, name=t.name, test_name=t.test_name, column_name=t.column_name, last=latest.get(t.id))
            for t in tests
        ],
        raw_code=n.raw_code,
        compiled_code=n.compiled_code,
        parents=[d for d in n.depends_on if d in m.nodes and m.nodes[d].resource_type != "test"],
        children=[g.id for g in graph if node_id in g.depends_on],
        history=history[:10],
    )


def run_results(s: Session, root: Path, run: Run) -> RunResults:
    keys = [t.key for t in tasks_of_runs(s, [run.id])[run.id]]
    artifacts = RunArtifacts(root, run.id, keys)
    m = artifacts.manifest()
    rows = []
    for task, r in artifacts.results():
        node = m.nodes.get(r.unique_id) if m else None
        rows.append(
            RunResultOut(
                unique_id=r.unique_id,
                name=node.name if node else r.unique_id.split(".")[-1],
                resource_type=node.resource_type if node else r.unique_id.split(".")[0],
                task=task,
                status=r.status,
                execution_time=round(r.execution_time, 3),
                message=r.message,
                failures=r.failures,
                rows_affected=r.rows_affected,
            )
        )
    return RunResults(run_id=run.id, available=bool(rows), results=rows)
