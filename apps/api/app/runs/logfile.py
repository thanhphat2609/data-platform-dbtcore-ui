"""Following a log file that another task is still writing (runs, Studio terminal commands)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Callable
from pathlib import Path


async def follow_file(path: Path, active: Callable[[], bool], poll_seconds: float = 0.5) -> AsyncIterator[str]:
    """Yield the file's lines from the start, then new ones until ``active()`` is false."""
    offset, partial = 0, ""
    while True:
        still_active = active()
        if path.exists():
            with path.open("r", encoding="utf-8", errors="replace") as f:
                f.seek(offset)
                chunk = f.read()
                offset = f.tell()
            lines = (partial + chunk).split("\n")
            partial = lines.pop()  # keep an unfinished last line for the next read
            for line in lines:
                yield line
        if not still_active:
            if partial:
                yield partial
            return
        await asyncio.sleep(poll_seconds)
