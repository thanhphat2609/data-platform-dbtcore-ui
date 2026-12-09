"""Sign-in: first-admin setup, login, logout, the current caller, changing one's password."""

import threading
import time
from collections import deque

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import _bearer, current, is_bootstrap, require_auth
from ..db.models import User
from ..users import audit, sessions
from ..users.passwords import DUMMY_HASH, check_policy, hash_password, verify_password
from ..users.principal import Principal
from .deps import get_session, new_id, unprocessable
from .users import UserOut, normal_email, user_out

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])

MAX_FAILURES = 10  # per email and per client address
WINDOW_SECONDS = 15 * 60


class Throttle:
    """Failed sign-ins per key in a sliding window (in memory: one API process, see ADR 0010)."""

    def __init__(self) -> None:
        self._failures: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def blocked(self, *keys: str) -> bool:
        now = time.monotonic()
        with self._lock:
            for key in keys:
                q = self._failures.get(key)
                while q and now - q[0] > WINDOW_SECONDS:
                    q.popleft()
                if q and len(q) >= MAX_FAILURES:
                    return True
        return False

    def fail(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._failures.setdefault(key, deque()).append(time.monotonic())

    def clear(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)


class Status(BaseModel):
    setup_required: bool  # no user yet: the first admin is created with a bootstrap token


class Login(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=256)


class Setup(BaseModel):
    email: str
    name: str = Field(min_length=1, max_length=100)
    password: str


class PasswordChange(BaseModel):
    current_password: str = Field(max_length=256)
    new_password: str


class Me(BaseModel):
    kind: str
    name: str
    role: str
    project_id: str | None
    user: UserOut | None


def _set_cookie(request: Request, response: Response, token: str) -> None:
    st = request.app.state.settings
    response.set_cookie(
        sessions.COOKIE,
        token,
        max_age=st.session_hours * 3600,
        httponly=True,
        secure=st.secure_cookies,
        samesite="lax",
        path="/",
    )


@router.get("/status", response_model=Status)
def auth_status(s: Session = Depends(get_session)) -> Status:
    return Status(setup_required=not s.scalar(select(func.count()).select_from(User)))


@router.post("/setup", response_model=UserOut, status_code=201)
def setup(
    body: Setup,
    request: Request,
    response: Response,
    cred: HTTPAuthorizationCredentials | None = Depends(_bearer),
    s: Session = Depends(get_session),
) -> UserOut:
    """Create the first admin. Needs a bootstrap token (DBTUI_API_TOKENS), and only while there is no user."""
    if cred is None or not is_bootstrap(request, cred.credentials):
        raise HTTPException(401, "Creating the first admin needs a bootstrap API token (DBTUI_API_TOKENS)")
    if s.scalar(select(func.count()).select_from(User)):
        raise HTTPException(409, "Setup is done: sign in, or ask an admin for an account")
    try:
        email = normal_email(body.email)
        check_policy(body.password)
    except ValueError as exc:
        raise unprocessable(exc) from None
    user = User(
        id=new_id(), email=email, name=body.name.strip(), role="admin", password_hash=hash_password(body.password)
    )
    s.add(user)
    s.flush()
    _set_cookie(request, response, sessions.start(s, user, request.app.state.settings.session_hours))
    audit.record(s, None, "auth.setup", user.id, actor_name=email)
    s.commit()
    return user_out(user)


@router.post("/login", response_model=UserOut)
def login(body: Login, request: Request, response: Response, s: Session = Depends(get_session)) -> UserOut:
    email = body.email.strip().lower()
    client = f"ip:{request.client.host if request.client else '?'}"
    throttle: Throttle = request.app.state.login_throttle
    if throttle.blocked(email, client):
        raise HTTPException(429, "Too many failed sign-ins. Wait 15 minutes and try again.")
    user = s.scalar(select(User).where(User.email == email))
    ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if not ok or user is None or user.disabled_at is not None:
        throttle.fail(email, client)
        audit.record(s, None, "auth.login_failed", user.id if user else None, actor_name=email or "?")
        s.commit()
        raise HTTPException(401, "Wrong email or password")
    throttle.clear(email)
    _set_cookie(request, response, sessions.start(s, user, request.app.state.settings.session_hours))
    principal = Principal(kind="user", id=user.id, name=user.email, role=user.role, user_id=user.id)
    audit.record(s, principal, "auth.login", user.id)
    s.commit()
    return user_out(user)


@router.post("/logout", status_code=204, dependencies=[Depends(require_auth)])
def logout(request: Request, s: Session = Depends(get_session)) -> Response:
    token = request.cookies.get(sessions.COOKIE)
    if token:
        sessions.end(s, token)
        s.commit()
    response = Response(status_code=204)
    response.delete_cookie(sessions.COOKIE, path="/")
    return response


@router.get("/me", response_model=Me, dependencies=[Depends(require_auth)])
def me(request: Request, s: Session = Depends(get_session)) -> Me:
    p = current(request)
    user = s.get(User, p.user_id) if p.kind == "user" and p.user_id else None
    return Me(kind=p.kind, name=p.name, role=p.role, project_id=p.project_id, user=user_out(user) if user else None)


@router.post("/password", status_code=204, dependencies=[Depends(require_auth)])
def change_password(body: PasswordChange, request: Request, s: Session = Depends(get_session)) -> Response:
    p = current(request)
    user = s.get(User, p.user_id) if p.kind == "user" and p.user_id else None
    if user is None:
        raise HTTPException(400, "Only a signed-in user can change their password")
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(403, "The current password is wrong")
    try:
        check_policy(body.new_password)
    except ValueError as exc:
        raise unprocessable(exc) from None
    user.password_hash = hash_password(body.new_password)
    sessions.end_all(s, user.id, keep=request.cookies.get(sessions.COOKIE))  # sign out other browsers
    s.commit()
    return Response(status_code=204)
