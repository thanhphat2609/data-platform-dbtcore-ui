"""Response bodies of the lineage and results API."""

from datetime import datetime

from pydantic import BaseModel


class LastResult(BaseModel):
    status: str
    run_id: str
    task: str | None
    finished_at: datetime | None
    execution_time: float
    message: str | None = None
    failures: int | None = None


class TestSummary(BaseModel):
    total: int = 0
    passed: int = 0
    failed: int = 0  # fail or error
    warned: int = 0


class LineageNode(BaseModel):
    id: str
    name: str
    resource_type: str
    package: str
    materialized: str | None
    tags: list[str]
    depends_on: list[str]  # graph nodes only (no tests)
    last: LastResult | None
    tests: TestSummary


class Lineage(BaseModel):
    environment_id: str
    run_id: str | None  # the run whose manifest drew the graph
    generated_at: str | None
    dbt_version: str | None
    nodes: list[LineageNode]


class History(BaseModel):
    run_id: str
    created_at: datetime
    status: str
    execution_time: float


class ColumnOut(BaseModel):
    name: str
    description: str
    data_type: str | None
    tests: list[str]  # test ids on this column


class TestOut(BaseModel):
    id: str
    name: str
    test_name: str | None
    column_name: str | None
    last: LastResult | None


class NodeDetail(BaseModel):
    node: LineageNode
    path: str
    description: str
    relation: str | None
    columns: list[ColumnOut]
    tests: list[TestOut]
    raw_code: str
    compiled_code: str | None
    parents: list[str]
    children: list[str]
    history: list[History]


class RunResultOut(BaseModel):
    unique_id: str
    name: str
    resource_type: str
    task: str | None
    status: str
    execution_time: float
    message: str | None
    failures: int | None
    rows_affected: int | None


class RunResults(BaseModel):
    run_id: str
    available: bool  # False when the run kept no run_results.json (failed before dbt ran, too old)
    results: list[RunResultOut]
