"""Browser sign-in sessions: a random token in an HttpOnly cookie; only its SHA-256 hash is stored."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..db.models import User, UserSession

COOKIE = "dbtui_session"
CSRF_HEADER = "x-requested-with"  # cookie-authenticated writes must send "X-Requested-With: dbtui"
CSRF_VALUE = "dbtui"
SEEN_RESOLUTION = timedelta(minutes=1)


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start(s: Session, user: User, hours: int) -> str:
    """A new session for the user; returns the cookie value (never stored)."""
    token = "dbtus_" + secrets.token_urlsafe(32)
    now = datetime.now(UTC)
    s.add(
        UserSession(
            id=uuid4().hex[:12],
            token_hash=_hash(token),
            user_id=user.id,
            created_at=now,
            expires_at=now + timedelta(hours=hours),
            last_seen_at=now,
        )
    )
    user.last_login_at = now
    # Expired sessions are only dead rows: clear them while we are here.
    s.execute(delete(UserSession).where(UserSession.expires_at < now))
    return token


def user_of(s: Session, token: str) -> User | None:
    """The active user of a session cookie, or None (unknown, expired, or the user is disabled)."""
    now = datetime.now(UTC)
    row = s.execute(
        select(UserSession, User)
        .join(User, UserSession.user_id == User.id)
        .where(UserSession.token_hash == _hash(token), UserSession.expires_at > now, User.disabled_at.is_(None))
    ).first()
    if row is None:
        return None
    session, user = row
    if now - session.last_seen_at > SEEN_RESOLUTION:
        s.execute(update(UserSession).where(UserSession.id == session.id).values(last_seen_at=now))
        s.commit()
    return user


def end(s: Session, token: str) -> None:
    s.execute(delete(UserSession).where(UserSession.token_hash == _hash(token)))


def end_all(s: Session, user_id: str, keep: str | None = None) -> None:
    """Sign a user out everywhere (on disable, role or password change), optionally keeping one session."""
    q = delete(UserSession).where(UserSession.user_id == user_id)
    if keep:
        q = q.where(UserSession.token_hash != _hash(keep))
    s.execute(q)
