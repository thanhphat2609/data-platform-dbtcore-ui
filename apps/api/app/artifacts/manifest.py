"""dbt's manifest.json, reduced to what the UI shows: nodes, their parents, columns, tests and code.

Manifests of real projects run to many megabytes (most of it macros), so each is parsed once and
kept, slimmed, in a small cache keyed by path and modification time.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .cache import FileCache

GRAPH_TYPES = ("model", "seed", "snapshot", "source", "exposure", "analysis", "metric", "semantic_model")


@dataclass
class Column:
    name: str
    description: str = ""
    data_type: str | None = None


@dataclass
class Node:
    id: str
    name: str
    resource_type: str
    package: str
    path: str = ""
    description: str = ""
    materialized: str | None = None
    tags: list[str] = field(default_factory=list)
    database: str | None = None
    schema: str | None = None
    relation: str | None = None  # e.g. "analytics"."customers"
    depends_on: list[str] = field(default_factory=list)
    columns: list[Column] = field(default_factory=list)
    raw_code: str = ""
    compiled_code: str | None = None
    # tests only
    attached_to: str | None = None
    column_name: str | None = None
    test_name: str | None = None


@dataclass
class Manifest:
    dbt_version: str
    generated_at: str
    project: str | None
    nodes: dict[str, Node]

    def graph_nodes(self) -> list[Node]:
        return [n for n in self.nodes.values() if n.resource_type in GRAPH_TYPES]

    def tests_of(self, node_id: str) -> list[Node]:
        return [n for n in self.nodes.values() if n.resource_type == "test" and n.attached_to == node_id]


def _node(raw: dict) -> Node:
    config = raw.get("config") or {}
    test = raw.get("test_metadata") or {}
    rtype = raw.get("resource_type", "")
    name = raw.get("name", "")
    if rtype == "source":
        name = f"{raw.get('source_name', '')}.{name}"
    deps = (raw.get("depends_on") or {}).get("nodes") or []
    attached = raw.get("attached_node")
    if rtype == "test" and not attached:  # dbt < 1.5: the last model it refers to
        attached = next((d for d in reversed(deps) if not d.startswith("test.")), None)
    return Node(
        id=raw.get("unique_id", ""),
        name=name,
        resource_type=rtype,
        package=raw.get("package_name", ""),
        path=raw.get("original_file_path") or raw.get("path") or "",
        description=raw.get("description") or "",
        materialized=config.get("materialized"),
        tags=list(raw.get("tags") or config.get("tags") or []),
        database=raw.get("database"),
        schema=raw.get("schema"),
        relation=raw.get("relation_name"),
        depends_on=list(dict.fromkeys(deps)),
        columns=[
            Column(name=c.get("name", k), description=c.get("description") or "", data_type=c.get("data_type"))
            for k, c in (raw.get("columns") or {}).items()
        ],
        raw_code=raw.get("raw_code") or raw.get("raw_sql") or "",
        compiled_code=raw.get("compiled_code") or raw.get("compiled_sql"),
        attached_to=attached if rtype == "test" else None,
        column_name=raw.get("column_name") or (test.get("kwargs") or {}).get("column_name"),
        test_name=test.get("name") if rtype == "test" else None,
    )


def parse_manifest(data: dict) -> Manifest:
    meta = data.get("metadata") or {}
    nodes: dict[str, Node] = {}
    for section in ("nodes", "sources", "exposures", "metrics", "semantic_models"):
        for raw in (data.get(section) or {}).values():
            node = _node(raw)
            if node.id:
                nodes[node.id] = node
    return Manifest(
        dbt_version=meta.get("dbt_version", ""),
        generated_at=meta.get("generated_at", ""),
        project=meta.get("project_name"),
        nodes=nodes,
    )


_cache: FileCache[Manifest] = FileCache(lambda path: parse_manifest(json.loads(path.read_bytes())), size=16)


def load_manifest(path: Path) -> Manifest | None:
    """The parsed manifest, or None if the file is missing or not a dbt manifest."""
    return _cache.get(path)
