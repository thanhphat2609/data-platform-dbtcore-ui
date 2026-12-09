"""The audit log (admins only): newest first, filtered by actor, action or target."""

from datetime import datetime

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import AuditEvent
from .deps import get_session

router = APIRouter(prefix="/api/v1", tags=["audit"])


class AuditOut(BaseModel):
    id: str
    at: datetime
    actor_kind: str
    actor_id: str | None
    actor_name: str
    action: str
    target_id: str | None
    detail: str | None


@router.get("/audit", response_model=list[AuditOut])
def audit_log(
    actor: str | None = None,
    action: str | None = None,
    target_id: str | None = None,
    before: datetime | None = None,
    limit: int = 100,
    s: Session = Depends(get_session),
) -> list[AuditOut]:
    q = select(AuditEvent).order_by(AuditEvent.at.desc(), AuditEvent.id.desc()).limit(max(1, min(limit, 500)))
    if actor:
        q = q.where(AuditEvent.actor_name.contains(actor))
    if action:
        q = q.where(AuditEvent.action.startswith(action))
    if target_id:
        q = q.where(AuditEvent.target_id == target_id)
    if before:
        q = q.where(AuditEvent.at < before)
    return [AuditOut.model_validate(e, from_attributes=True) for e in s.scalars(q)]
