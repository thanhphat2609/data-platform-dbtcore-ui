"""API tokens created in the UI. The token itself is returned once, at creation.

A token belongs to the user who made it, acts with at most their role (the lower of the two, also
after the user's role changes), and can be limited to one project. Users see and revoke their own
tokens; admins see and revoke all.
"""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import current, generate_token, hash_token
from ..db.models import ApiToken, Project, User
from ..users.principal import RANK, ROLES
from .deps import get_session, new_id, not_found

router = APIRouter(prefix="/api/v1", tags=["tokens"])


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)
    role: str | None = None  # default: the creator's role
    project_id: str | None = None  # limit the token to one project


class TokenOut(BaseModel):
    id: str
    name: str
    prefix: str
    role: str
    project_id: str | None
    project_name: str | None
    owner_email: str | None
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class TokenCreated(TokenOut):
    token: str  # shown once; only its hash is stored


def _out(t: ApiToken, project: str | None, owner: str | None) -> TokenOut:
    return TokenOut(
        id=t.id,
        name=t.name,
        prefix=t.prefix,
        role=t.role,
        project_id=t.project_id,
        project_name=project,
        owner_email=owner,
        created_at=t.created_at,
        last_used_at=t.last_used_at,
        revoked_at=t.revoked_at,
    )


def _query():  # noqa: ANN202
    return (
        select(ApiToken, Project.name, User.email)
        .outerjoin(Project, ApiToken.project_id == Project.id)
        .outerjoin(User, ApiToken.user_id == User.id)
        .order_by(ApiToken.created_at.desc())
    )


@router.get("/tokens", response_model=list[TokenOut])
def list_tokens(request: Request, s: Session = Depends(get_session)) -> list[TokenOut]:
    p = current(request)
    q = _query() if p.at_least("admin") else _query().where(ApiToken.user_id == p.user_id)
    return [_out(*row) for row in s.execute(q)]


@router.post("/tokens", response_model=TokenCreated, status_code=201)
def create_token(body: TokenIn, request: Request, s: Session = Depends(get_session)) -> TokenCreated:
    p = current(request)
    role = body.role or p.role
    if role not in ROLES:
        raise HTTPException(422, f"Role must be one of {', '.join(ROLES)}")
    if RANK[role] > RANK[p.role]:
        raise HTTPException(403, f"A token cannot have more rights than you ({p.role})")
    project = s.get(Project, body.project_id) if body.project_id else None
    if body.project_id and project is None:
        raise not_found("Project")
    token = generate_token()
    row = ApiToken(
        id=new_id(),
        name=body.name.strip(),
        token_hash=hash_token(token),
        prefix=token[:12],
        user_id=p.user_id,
        role=role,
        project_id=body.project_id,
    )
    s.add(row)
    s.commit()
    owner = s.get(User, p.user_id).email if p.user_id else None
    return TokenCreated(**_out(row, project.name if project else None, owner).model_dump(), token=token)


@router.delete("/tokens/{token_id}", status_code=204)
def revoke_token(token_id: str, request: Request, s: Session = Depends(get_session)) -> Response:
    """Revoke (kept in the list, marked revoked, so its last use stays visible)."""
    p = current(request)
    row = s.get(ApiToken, token_id)
    if row is None or not (p.at_least("admin") or (p.user_id and row.user_id == p.user_id)):
        raise not_found("Token")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        s.commit()
    return Response(status_code=204)
