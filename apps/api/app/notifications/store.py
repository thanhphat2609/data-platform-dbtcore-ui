"""Which channels a job reports to, and which outcomes."""

from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..db.models import Job, JobNotification, NotificationChannel

OUTCOMES = ("failed", "success", "cancelled")


def check_notify_on(values: list[str]) -> list[str]:
    unknown = sorted(set(values) - set(OUTCOMES))
    if unknown:
        raise ValueError(f"Notify on {', '.join(unknown)}? Use {', '.join(OUTCOMES)}")
    return [o for o in OUTCOMES if o in values]


def channels_of(s: Session, job_id: str) -> list[str]:
    return list(s.scalars(select(JobNotification.channel_id).where(JobNotification.job_id == job_id)))


def set_channels(s: Session, job: Job, channel_ids: list[str]) -> None:
    ids = list(dict.fromkeys(channel_ids))
    known = set(s.scalars(select(NotificationChannel.id).where(NotificationChannel.id.in_(ids))))
    if missing := [i for i in ids if i not in known]:
        raise ValueError(f"Notification channel not found: {missing[0]}")
    s.execute(delete(JobNotification).where(JobNotification.job_id == job.id))
    s.add_all(JobNotification(job_id=job.id, channel_id=i) for i in ids)
