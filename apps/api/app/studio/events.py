"""Reading what dbt printed with ``--log-format json``: compiled SQL, preview rows and errors.

Each line is one event, e.g. ``{"info": {"name": "CompiledNode", "level": "info", ...}, "data": {...}}``.
Lines that are not JSON (an image that prints a banner) are kept as plain log text.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field

MAX_ROWS = 500


@dataclass
class Outcome:
    ok: bool = False
    compiled: str | None = None
    columns: list[str] = field(default_factory=list)
    rows: list[list] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    log: list[str] = field(default_factory=list)  # readable lines, for when something goes wrong


def _rows(preview: object) -> tuple[list[str], list[list]]:
    if isinstance(preview, str):
        try:
            preview = json.loads(preview)
        except ValueError:
            return [], []
    if not isinstance(preview, list):
        return [], []
    columns: list[str] = []
    for row in preview:
        if isinstance(row, dict):
            columns += [k for k in row if k not in columns]
    rows = [[row.get(c) for c in columns] for row in preview[:MAX_ROWS] if isinstance(row, dict)]
    return columns, rows


def read_events(lines: list[str]) -> Outcome:
    out = Outcome()
    for line in lines:
        try:
            event = json.loads(line)
            info, data = event["info"], event.get("data") or {}
        except (ValueError, KeyError, TypeError):
            if line.strip():
                out.log.append(line)
            continue
        name, level = info.get("name"), info.get("level")
        if name == "CompiledNode":
            out.compiled = data.get("compiled")
        elif name == "ShowNode":
            out.columns, out.rows = _rows(data.get("preview"))
            out.compiled = out.compiled or data.get("compiled")
        if level == "error":
            text = data.get("exc") or info.get("msg") or ""
            if text and text not in out.errors:
                out.errors.append(str(text))
        msg = info.get("msg")
        if msg and name not in ("CompiledNode", "ShowNode"):
            out.log.append(str(msg))
    return out
