"""Runs of one job take turns, in the order they were submitted (ADR 0008).

``join`` puts a run at the end of its job's line and returns an event that is set when it is the run's
turn; ``leave`` hands the turn to the next run. Pull request runs and ad hoc runs do not queue.
"""

from __future__ import annotations

import asyncio
import collections


class JobTurns:
    def __init__(self) -> None:
        self._lines: dict[str, collections.deque[asyncio.Event]] = {}

    def join(self, job_id: str | None, pull_request: int | None) -> asyncio.Event | None:
        if not job_id or pull_request:
            return None
        line = self._lines.setdefault(job_id, collections.deque())
        turn = asyncio.Event()
        line.append(turn)
        if len(line) == 1:
            turn.set()
        return turn

    def leave(self, job_id: str, turn: asyncio.Event) -> None:
        line = self._lines[job_id]
        line.remove(turn)
        if line:
            line[0].set()
        else:
            del self._lines[job_id]
