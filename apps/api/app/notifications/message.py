"""What a notification says about a finished run: one summary, three formats (text, Slack, webhook JSON)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

ICONS = {"success": "✅", "failed": "❌", "cancelled": "⏹️"}
WORDS = {"success": "succeeded", "failed": "failed", "cancelled": "was cancelled"}


@dataclass
class RunSummary:
    run_id: str
    status: str  # success | failed | cancelled
    job: str
    project: str
    environment: str
    trigger: str
    started_at: datetime | None
    finished_at: datetime | None
    error: str | None = None
    failed_tasks: list[str] = field(default_factory=list)
    url: str | None = None  # the run's page, when the public URL is known

    @property
    def duration(self) -> str:
        if not self.started_at or not self.finished_at:
            return "-"
        seconds = int((self.finished_at - self.started_at).total_seconds())
        minutes, seconds = divmod(seconds, 60)
        return f"{minutes}m {seconds:02d}s" if minutes else f"{seconds}s"

    @property
    def title(self) -> str:
        return f"Job {self.job} {WORDS.get(self.status, self.status)} in {self.project} / {self.environment}"


def text(s: RunSummary) -> str:
    lines = [f"{ICONS.get(s.status, '')} {s.title}".strip(), f"Run {s.run_id} · {s.trigger} · {s.duration}"]
    if s.failed_tasks:
        lines.append("Failed tasks: " + ", ".join(s.failed_tasks))
    if s.error:
        lines.append(f"Error: {s.error[:500]}")
    if s.url:
        lines.append(s.url)
    return "\n".join(lines)


def slack(s: RunSummary) -> dict:
    """An incoming-webhook message: plain text (also the fallback of notifications), and a link."""
    body = text(s)
    if s.url:
        body = body.replace(s.url, f"<{s.url}|Open the run>")
    return {"text": body}


def webhook(s: RunSummary) -> dict:
    def iso(dt: datetime | None) -> str | None:
        return dt.isoformat() if dt else None

    return {
        "event": "run.finished",
        "run": {
            "id": s.run_id,
            "status": s.status,
            "job": s.job,
            "project": s.project,
            "environment": s.environment,
            "trigger": s.trigger,
            "started_at": iso(s.started_at),
            "finished_at": iso(s.finished_at),
            "error": s.error,
            "failed_tasks": s.failed_tasks,
            "url": s.url,
        },
        "text": text(s),
    }
