"""/notification-channels: where job runs are reported (Slack, webhooks, email). Admins manage them;
everyone can list them (to pick channels for a job). URLs carry their own credential: stored encrypted,
never returned, only their host."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..connections.secrets import SecretBox, SecretsUnavailable
from ..db.models import NotificationChannel, utcnow
from ..notifications.message import RunSummary
from ..notifications.send import NotifyError, Sender
from ..validation import check_project_name
from .deps import get_session, get_settings, new_id, not_found, unprocessable

router = APIRouter(prefix="/api/v1", tags=["notifications"])
KINDS = ("slack", "webhook", "email")
EMAIL = re.compile(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+")
MAX_RECIPIENTS = 20


class ChannelIn(BaseModel):
    name: str
    kind: str
    url: str | None = None  # slack and webhook
    recipients: list[str] = []  # email


class ChannelPatch(BaseModel):
    name: str | None = None
    url: str | None = None  # empty or missing keeps the stored URL
    recipients: list[str] | None = None


class ChannelOut(BaseModel):
    id: str
    name: str
    kind: str
    url_host: str | None  # where it posts to; the URL itself is never returned
    recipients: list[str]
    created_at: datetime
    updated_at: datetime


def check_url(url: str) -> str:
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme not in ("https", "http") or not parts.hostname or len(url) > 2000:
        raise ValueError("Give the full webhook URL, starting with https://")
    return url


def check_recipients(values: list[str]) -> list[str]:
    emails = list(dict.fromkeys(v.strip() for v in values if v.strip()))
    if not emails or len(emails) > MAX_RECIPIENTS:
        raise ValueError(f"Give 1 to {MAX_RECIPIENTS} email addresses")
    if bad := [e for e in emails if not EMAIL.fullmatch(e)]:
        raise ValueError(f"Not an email address: {bad[0]}")
    return emails


def _out(c: NotificationChannel, box: SecretBox) -> ChannelOut:
    try:
        url = box.decrypt(c.url_encrypted).get("url") if c.url_encrypted else None
    except SecretsUnavailable:
        url = None
    return ChannelOut(
        id=c.id,
        name=c.name,
        kind=c.kind,
        url_host=urlsplit(url).hostname if url else None,
        recipients=list(c.recipients or []),
        created_at=c.created_at,
        updated_at=c.updated_at,
    )


def _commit(s: Session, name: str) -> None:
    try:
        s.commit()
    except IntegrityError:
        s.rollback()
        raise HTTPException(409, f"A channel named '{name}' already exists") from None


@router.get("/notification-channels", response_model=list[ChannelOut])
def list_channels(s: Session = Depends(get_session), st: Settings = Depends(get_settings)) -> list[ChannelOut]:
    box = SecretBox(st.secret_key)
    return [_out(c, box) for c in s.scalars(select(NotificationChannel).order_by(NotificationChannel.name))]


@router.post("/notification-channels", response_model=ChannelOut, status_code=201)
def create_channel(body: ChannelIn, s: Session = Depends(get_session), st: Settings = Depends(get_settings)):
    box = SecretBox(st.secret_key)
    try:
        if body.kind not in KINDS:
            raise ValueError(f"Kind must be one of {', '.join(KINDS)}")
        channel = NotificationChannel(id=new_id(), name=check_project_name(body.name), kind=body.kind, recipients=[])
        if body.kind == "email":
            channel.recipients = check_recipients(body.recipients)
        else:
            channel.url_encrypted = box.encrypt({"url": check_url(body.url or "")})
    except (ValueError, SecretsUnavailable) as exc:
        raise unprocessable(ValueError(str(exc))) from None
    s.add(channel)
    _commit(s, body.name)
    return _out(channel, box)


@router.patch("/notification-channels/{channel_id}", response_model=ChannelOut)
def update_channel(
    channel_id: str, body: ChannelPatch, s: Session = Depends(get_session), st: Settings = Depends(get_settings)
):
    channel = s.get(NotificationChannel, channel_id)
    if channel is None:
        raise not_found("Channel")
    box = SecretBox(st.secret_key)
    try:
        if body.name is not None:
            channel.name = check_project_name(body.name)
        if body.url and channel.kind != "email":
            channel.url_encrypted = box.encrypt({"url": check_url(body.url)})
        if body.recipients is not None and channel.kind == "email":
            channel.recipients = check_recipients(body.recipients)
    except (ValueError, SecretsUnavailable) as exc:
        raise unprocessable(ValueError(str(exc))) from None
    channel.updated_at = utcnow()
    _commit(s, channel.name)
    return _out(channel, box)


@router.delete("/notification-channels/{channel_id}", status_code=204)
def delete_channel(channel_id: str, s: Session = Depends(get_session)) -> Response:
    channel = s.get(NotificationChannel, channel_id)
    if channel is None:
        raise not_found("Channel")
    s.delete(channel)  # jobs stop reporting to it (job_notifications rows cascade)
    s.commit()
    return Response(status_code=204)


@router.post("/notification-channels/{channel_id}/test")
async def test_channel(channel_id: str, request: Request) -> dict:
    """Send a sample message, to check the URL or the email setup."""
    st: Settings = request.app.state.settings
    with request.app.state.sessions() as s:
        channel = s.get(NotificationChannel, channel_id)
        if channel is None:
            raise not_found("Channel")
        kind, recipients = channel.kind, list(channel.recipients or [])
        try:
            url = (
                SecretBox(st.secret_key).decrypt(channel.url_encrypted).get("url", "") if channel.url_encrypted else ""
            )
        except SecretsUnavailable as exc:
            raise HTTPException(409, str(exc)) from None
    now = datetime.now(UTC)
    sample = RunSummary(
        run_id="test", status="success", job="test-message", project="dbtui", environment="-", trigger="test",
        started_at=now, finished_at=now, url=st.public_url.rstrip("/") or None,
    )  # fmt: skip
    sender: Sender = request.app.state.notifier_sender
    try:
        await sender.send(kind, url, recipients, sample)
    except NotifyError as exc:
        raise HTTPException(502, str(exc)) from None
    return {"ok": True}
