"""Who is calling, and may they call this route. Every endpoint except health and the GitHub webhook.

A caller is one of:
- a bootstrap token from DBTUI_API_TOKENS: admin, no user (first setup, automation configured by env);
- an API token created in the UI (only its SHA-256 hash is stored): the lower of its own role and its
  owner's, optionally limited to one project; revoked or owned by a disabled user = refused;
- a signed-in browser (session cookie). Writes from a browser must send `X-Requested-With: dbtui`,
  which a cross-site form cannot, so a cookie alone never changes anything (CSRF).
Then the route's required role comes from app/users/policy.py. See ADR 0010.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .db.models import ApiToken, User
from .users import sessions
from .users.policy import authorize
from .users.principal import SYSTEM, Principal, lower_role

TOKEN_PREFIX = "dbtui_"
LAST_USED_RESOLUTION = timedelta(minutes=1)  # do not write on every request
SAFE = {"GET", "HEAD", "OPTIONS"}

_bearer = HTTPBearer(auto_error=False)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def generate_token() -> str:
    return TOKEN_PREFIX + secrets.token_urlsafe(32)


def _unauthorized() -> HTTPException:
    return HTTPException(
        status.HTTP_401_UNAUTHORIZED, "Sign in, or send a valid API token", headers={"WWW-Authenticate": "Bearer"}
    )


def is_bootstrap(request: Request, presented: str) -> bool:
    return any(secrets.compare_digest(presented.encode(), t.encode()) for t in request.app.state.settings.token_set)


def identify(request: Request, cred: HTTPAuthorizationCredentials | None) -> Principal:
    if cred is not None:
        if is_bootstrap(request, cred.credentials):
            return SYSTEM
        if cred.credentials.startswith(TOKEN_PREFIX):
            with request.app.state.sessions() as s:
                found = _stored_token(s, cred.credentials)
            if found:
                return found
        raise _unauthorized()
    cookie = request.cookies.get(sessions.COOKIE)
    if cookie:
        with request.app.state.sessions() as s:
            user = sessions.user_of(s, cookie)
        if user is not None:
            if request.method not in SAFE and request.headers.get(sessions.CSRF_HEADER) != sessions.CSRF_VALUE:
                raise HTTPException(403, "Missing the X-Requested-With: dbtui header")
            return Principal(kind="user", id=user.id, name=user.email, role=user.role, user_id=user.id)
    raise _unauthorized()


def _stored_token(s: Session, presented: str) -> Principal | None:
    row = s.execute(
        select(ApiToken, User)
        .outerjoin(User, ApiToken.user_id == User.id)
        .where(ApiToken.token_hash == hash_token(presented), ApiToken.revoked_at.is_(None))
    ).first()
    if row is None:
        return None
    token, owner = row
    if token.user_id is not None and (owner is None or owner.disabled_at is not None):
        return None
    now = datetime.now(UTC)
    if token.last_used_at is None or now - token.last_used_at > LAST_USED_RESOLUTION:
        s.execute(update(ApiToken).where(ApiToken.id == token.id).values(last_used_at=now))
        s.commit()
    role = lower_role(token.role, owner.role) if owner else token.role
    name = f"token {token.name}" + (f" ({owner.email})" if owner else "")
    return Principal(
        kind="token", id=token.id, name=name, role=role, user_id=token.user_id, project_id=token.project_id
    )


def require_auth(request: Request, cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    principal = identify(request, cred)
    route = request.scope.get("route")
    authorize(principal, request.method, route.path if route else request.url.path)
    request.state.principal = principal
    return principal


def current(request: Request) -> Principal:
    """The caller, for routes that act on it (filter by project, record who started a run)."""
    return request.state.principal
