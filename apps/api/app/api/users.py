"""Users (admins only): add, change role or name, reset a password, disable. Nobody signs up alone."""

import re
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..auth import current
from ..db.models import User
from ..users import sessions
from ..users.passwords import check_policy, hash_password
from ..users.principal import ROLES
from .deps import get_session, new_id, not_found, unprocessable

router = APIRouter(prefix="/api/v1", tags=["users"])
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def normal_email(email: str) -> str:
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL.match(email):
        raise ValueError("Enter a valid email address")
    return email


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    role: str
    created_at: datetime
    last_login_at: datetime | None
    disabled: bool


class UserIn(BaseModel):
    email: str
    name: str = Field(min_length=1, max_length=100)
    role: str = "viewer"
    password: str  # first password, set by the admin and passed on to the user, who can change it


class UserPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    role: str | None = None
    disabled: bool | None = None
    password: str | None = None


def user_out(u: User) -> UserOut:
    return UserOut(
        id=u.id,
        email=u.email,
        name=u.name,
        role=u.role,
        created_at=u.created_at,
        last_login_at=u.last_login_at,
        disabled=u.disabled_at is not None,
    )


def _check_role(role: str) -> None:
    if role not in ROLES:
        raise HTTPException(422, f"Role must be one of {', '.join(ROLES)}")


def _active_admins(s: Session) -> int:
    return s.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.disabled_at.is_(None)))


@router.get("/users", response_model=list[UserOut])
def list_users(s: Session = Depends(get_session)) -> list[UserOut]:
    return [user_out(u) for u in s.scalars(select(User).order_by(User.email))]


@router.post("/users", response_model=UserOut, status_code=201)
def create_user(body: UserIn, s: Session = Depends(get_session)) -> UserOut:
    _check_role(body.role)
    try:
        email = normal_email(body.email)
        check_policy(body.password)
    except ValueError as exc:
        raise unprocessable(exc) from None
    if s.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "A user with this email exists")
    user = User(
        id=new_id(), email=email, name=body.name.strip(), role=body.role, password_hash=hash_password(body.password)
    )
    s.add(user)
    s.commit()
    return user_out(user)


@router.patch("/users/{user_id}", response_model=UserOut)
def update_user(user_id: str, body: UserPatch, request: Request, s: Session = Depends(get_session)) -> UserOut:
    user = s.get(User, user_id)
    if user is None:
        raise not_found("User")
    was_admin = user.role == "admin" and user.disabled_at is None
    if body.role is not None:
        _check_role(body.role)
        user.role = body.role
    if body.name is not None:
        user.name = body.name.strip()
    if body.disabled is not None:
        user.disabled_at = (user.disabled_at or datetime.now(UTC)) if body.disabled else None
    if body.password is not None:
        try:
            check_policy(body.password)
        except ValueError as exc:
            raise unprocessable(exc) from None
        user.password_hash = hash_password(body.password)
    still_admin = user.role == "admin" and user.disabled_at is None
    if was_admin and not still_admin and _active_admins(s) <= 1:
        s.rollback()
        raise HTTPException(409, "Keep at least one active admin")
    if body.role is not None or body.disabled or body.password is not None:
        # New rights or a new password take effect everywhere at once. One's own browser stays signed in.
        mine = current(request).user_id == user.id
        sessions.end_all(s, user.id, keep=request.cookies.get(sessions.COOKIE) if mine else None)
    s.commit()
    return user_out(user)
