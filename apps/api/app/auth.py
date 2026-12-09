"""API-token auth for every endpoint except health (UI, CI, Airflow, scripts).

Two kinds of token are accepted:
- bootstrap tokens from DBTUI_API_TOKENS (for the first login, and for automation that is
  configured with environment variables);
- tokens created in the UI (Settings → API tokens). Only their SHA-256 hash is stored; they
  can be revoked, and record when they were last used.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update

from .db.models import ApiToken

TOKEN_PREFIX = "dbtui_"
LAST_USED_RESOLUTION = timedelta(minutes=1)  # do not write on every request

_bearer = HTTPBearer(auto_error=False)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def generate_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def require_token(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> None:
    if cred is not None:
        presented = cred.credentials
        for token in request.app.state.settings.token_set:
            if secrets.compare_digest(presented.encode(), token.encode()):
                return
        if presented.startswith(TOKEN_PREFIX) and _valid_stored_token(request, presented):
            return
    raise HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Invalid or missing API token", headers={"WWW-Authenticate": "Bearer"}
    )


def _valid_stored_token(request: Request, presented: str) -> bool:
    now = datetime.now(UTC)
    with request.app.state.sessions() as s:
        row = s.execute(
            select(ApiToken.id, ApiToken.last_used_at).where(
                ApiToken.token_hash == hash_token(presented), ApiToken.revoked_at.is_(None)
            )
        ).first()
        if row is None:
            return False
        last = row.last_used_at
        if last is None or now - (last.replace(tzinfo=UTC) if last.tzinfo is None else last) > LAST_USED_RESOLUTION:
            s.execute(update(ApiToken).where(ApiToken.id == row.id).values(last_used_at=now))
            s.commit()
        return True
