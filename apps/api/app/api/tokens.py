"""API tokens created in the UI. The token itself is returned once, at creation."""

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..auth import generate_token, hash_token
from ..db.models import ApiToken
from .deps import get_session, new_id, not_found

router = APIRouter(prefix="/api/v1", tags=["tokens"])


class TokenIn(BaseModel):
    name: str = Field(min_length=1, max_length=64)


class TokenOut(BaseModel):
    id: str
    name: str
    prefix: str
    created_at: datetime
    last_used_at: datetime | None
    revoked_at: datetime | None


class TokenCreated(TokenOut):
    token: str  # shown once; only its hash is stored


def _out(t: ApiToken) -> TokenOut:
    return TokenOut(
        id=t.id,
        name=t.name,
        prefix=t.prefix,
        created_at=t.created_at,
        last_used_at=t.last_used_at,
        revoked_at=t.revoked_at,
    )


@router.get("/tokens", response_model=list[TokenOut])
def list_tokens(s: Session = Depends(get_session)) -> list[TokenOut]:
    return [_out(t) for t in s.scalars(select(ApiToken).order_by(ApiToken.created_at.desc()))]


@router.post("/tokens", response_model=TokenCreated, status_code=201)
def create_token(body: TokenIn, s: Session = Depends(get_session)) -> TokenCreated:
    token = generate_token()
    row = ApiToken(id=new_id(), name=body.name.strip(), token_hash=hash_token(token), prefix=token[:12])
    s.add(row)
    s.commit()
    return TokenCreated(**_out(row).model_dump(), token=token)


@router.delete("/tokens/{token_id}", status_code=204)
def revoke_token(token_id: str, s: Session = Depends(get_session)) -> Response:
    """Revoke (kept in the list, marked revoked, so its last use stays visible)."""
    row = s.get(ApiToken, token_id)
    if row is None:
        raise not_found("Token")
    if row.revoked_at is None:
        row.revoked_at = datetime.now(UTC)
        s.commit()
    return Response(status_code=204)
